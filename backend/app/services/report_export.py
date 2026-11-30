"""Build privacy-sensitive project report downloads in PDF or XLSX format."""

from __future__ import annotations

import calendar
import io
import os
from datetime import date, datetime, time, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.enums import TaskStatus
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.task import Task
from app.models.user import User


class ReportType(str, Enum):
    MEMBERS = "MEMBERS"
    PERIOD = "PERIOD"


class ExportFormat(str, Enum):
    PDF = "PDF"
    XLSX = "XLSX"


class PeriodType(str, Enum):
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"
    MONTHLY = "MONTHLY"


STATUSES = (
    TaskStatus.TODO,
    TaskStatus.IN_PROGRESS,
    TaskStatus.REVIEW_TESTING,
    TaskStatus.DONE,
)
PDF_MEDIA_TYPE = "application/pdf"
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _safe_spreadsheet_text(value: str) -> str:
    """Prevent user-controlled names from being interpreted as spreadsheet formulas."""
    if value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _period_bounds(period: PeriodType, selected_date: date) -> tuple[date, date]:
    if period == PeriodType.DAILY:
        return selected_date, selected_date
    if period == PeriodType.WEEKLY:
        start = selected_date - timedelta(days=selected_date.weekday())
        return start, start + timedelta(days=6)
    start = selected_date.replace(day=1)
    end = selected_date.replace(day=calendar.monthrange(selected_date.year, selected_date.month)[1])
    return start, end


def _utc_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


def _member_report(db: Session, project_id: int, sprint_id: int | None) -> dict[str, Any]:
    members = (
        db.query(ProjectMember)
        .join(User, User.id == ProjectMember.user_id)
        .filter(ProjectMember.project_id == project_id)
        .order_by(User.full_name.asc(), User.id.asc())
        .all()
    )
    member_ids = [member.user_id for member in members]
    result = {
        member.user_id: {
            "name": member.user.full_name,
            "counts": {status.value: 0 for status in STATUSES},
            "done_points": 0,
        }
        for member in members
    }
    if not member_ids:
        return {"members": []}

    tasks_query = db.query(Task).filter(
        Task.project_id == project_id,
        Task.assignee_id.in_(member_ids),
        Task.status.in_(STATUSES),
    )
    if sprint_id is not None:
        tasks_query = tasks_query.filter(Task.sprint_id == sprint_id)

    for task in tasks_query.all():
        member = result.get(task.assignee_id)
        if member is None:
            continue
        task_status = task.status if isinstance(task.status, TaskStatus) else TaskStatus(task.status)
        member["counts"][task_status.value] += 1
        if task_status == TaskStatus.DONE:
            member["done_points"] += task.story_points or 0

    return {
        "members": [
            {
                "name": result[member.user_id]["name"],
                "counts": result[member.user_id]["counts"],
                "done_points": result[member.user_id]["done_points"],
            }
            for member in members
        ]
    }


def _period_report(
    db: Session, project_id: int, period: PeriodType, selected_date: date
) -> dict[str, Any]:
    start, end = _period_bounds(period, selected_date)
    end_exclusive = _utc_start(end + timedelta(days=1))
    start_at = _utc_start(start)

    # Use the dedicated completion timestamp when available, with updated_at for older schemas.
    completed_timestamp = func.coalesce(
        getattr(Task, "completed_at", Task.updated_at), Task.updated_at
    )
    created_rows = (
        db.query(Task.created_at)
        .filter(
            Task.project_id == project_id,
            Task.created_at >= start_at,
            Task.created_at < end_exclusive,
        )
        .all()
    )
    completed_rows = (
        db.query(completed_timestamp)
        .filter(
            Task.project_id == project_id,
            Task.status == TaskStatus.DONE,
            completed_timestamp >= start_at,
            completed_timestamp < end_exclusive,
        )
        .all()
    )

    series = {
        start + timedelta(days=offset): {"created": 0, "completed": 0}
        for offset in range((end - start).days + 1)
    }
    for (created_at,) in created_rows:
        if created_at:
            series[created_at.date()]["created"] += 1
    for (completed_at,) in completed_rows:
        if completed_at:
            series[completed_at.date()]["completed"] += 1

    return {
        "period": period.value,
        "from": start,
        "to": end,
        "created_count": sum(day["created"] for day in series.values()),
        "completed_count": sum(day["completed"] for day in series.values()),
        "series": [
            {"date": day, **counts}
            for day, counts in series.items()
        ],
    }


def _workbook(report: ReportType, data: dict[str, Any], project_name: str) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Kişi Raporu" if report == ReportType.MEMBERS else "Dönem Raporu"
    sheet.append([_safe_spreadsheet_text(project_name)])
    sheet["A1"].font = Font(bold=True, size=16, color="FFFFFF")
    sheet["A1"].fill = PatternFill("solid", fgColor="5B46A8")

    if report == ReportType.MEMBERS:
        sheet.append(
            [
                "Ekip üyesi",
                "Yapılacak",
                "Devam ediyor",
                "İncelemede",
                "Tamamlandı",
                "Tamamlanan puan",
            ]
        )
        for member in data["members"]:
            counts = member["counts"]
            sheet.append(
                [
                    _safe_spreadsheet_text(member["name"]),
                    counts[TaskStatus.TODO.value],
                    counts[TaskStatus.IN_PROGRESS.value],
                    counts[TaskStatus.REVIEW_TESTING.value],
                    counts[TaskStatus.DONE.value],
                    member["done_points"],
                ]
            )
    else:
        sheet.append(["Dönem", data["period"], "Başlangıç", data["from"], "Bitiş", data["to"]])
        sheet.append(
            [
                "Toplam oluşturulan",
                data["created_count"],
                "Toplam tamamlanan",
                data["completed_count"],
            ]
        )
        sheet.append(["Tarih", "Oluşturulan görev", "Tamamlanan görev"])
        for item in data["series"]:
            sheet.append([item["date"], item["created"], item["completed"]])
        for cell in (sheet["D2"], sheet["F2"]):
            cell.number_format = "yyyy-mm-dd"

    header_row = 2 if report == ReportType.MEMBERS else 4
    for cell in sheet[header_row]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="7865C2")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for column in sheet.columns:
        letter = column[0].column_letter
        width = max(len(str(cell.value or "")) for cell in column) + 2
        sheet.column_dimensions[letter].width = min(max(width, 14), 36)
    sheet.freeze_panes = f"A{header_row + 1}"
    sheet.auto_filter.ref = (
        f"A{header_row}:{get_column_letter(sheet.max_column)}{sheet.max_row}"
    )

    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def _find_pdf_font() -> Path:
    windows_dir = os.environ.get("WINDIR", r"C:\Windows")
    candidates = (
        Path(windows_dir) / "Fonts" / "arial.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise RuntimeError("PDF için Türkçe karakter destekli font bulunamadı.")


def _pdf_bytes(report: ReportType, data: dict[str, Any], project_name: str) -> bytes:
    if "LunoSans" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("LunoSans", str(_find_pdf_font())))

    output = io.BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=landscape(A4),
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=18 * mm,
        bottomMargin=16 * mm,
        title=f"{project_name} - LUNO raporu",
        author="LUNO",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "LunoTitle", parent=styles["Title"], fontName="LunoSans", fontSize=16, leading=20
    )
    body_style = ParagraphStyle(
        "LunoBody", parent=styles["BodyText"], fontName="LunoSans", fontSize=9, leading=12
    )
    heading = "Kişi bazlı görev raporu" if report == ReportType.MEMBERS else "Dönemsel görev raporu"
    content = [
        Paragraph("LUNO · " + heading, title_style),
        Spacer(1, 4 * mm),
        Paragraph("Proje: " + escape(project_name), body_style),
        Spacer(1, 4 * mm),
    ]

    if report == ReportType.MEMBERS:
        rows = [
            [
                "Ekip üyesi",
                "Yapılacak",
                "Devam ediyor",
                "İncelemede",
                "Tamamlandı",
                "Tamamlanan puan",
            ]
        ]
        for member in data["members"]:
            counts = member["counts"]
            rows.append(
                [
                    Paragraph(escape(member["name"]), body_style),
                    counts[TaskStatus.TODO.value],
                    counts[TaskStatus.IN_PROGRESS.value],
                    counts[TaskStatus.REVIEW_TESTING.value],
                    counts[TaskStatus.DONE.value],
                    member["done_points"],
                ]
            )
    else:
        content.extend(
            [
                Paragraph(
                    f"Dönem: {data['period']} · {data['from'].isoformat()} – {data['to'].isoformat()}",
                    body_style,
                ),
                Paragraph(
                    f"Oluşturulan görev: {data['created_count']} · Tamamlanan görev: {data['completed_count']}",
                    body_style,
                ),
                Spacer(1, 4 * mm),
            ]
        )
        rows = [["Tarih", "Oluşturulan görev", "Tamamlanan görev"]]
        rows.extend(
            [item["date"].isoformat(), item["created"], item["completed"]]
            for item in data["series"]
        )

    table = Table(rows, repeatRows=1, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#5B46A8")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, -1), "LunoSans"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("LEADING", (0, 0), (-1, -1), 11),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D5D0E7")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F2FA")]),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    content.append(table)
    document.build(content)
    return output.getvalue()


def build_report_export(
    *,
    db: Session,
    project_id: int,
    report: ReportType,
    file_format: ExportFormat,
    period: PeriodType,
    report_date: date,
    sprint_id: int | None,
) -> tuple[bytes, str, str]:
    project = db.query(Project).filter(Project.id == project_id).first()
    # get_project_member has already checked project existence; this guards direct service use.
    if project is None:
        raise ValueError("Rapor projesi bulunamadı.")

    data = (
        _member_report(db, project_id, sprint_id)
        if report == ReportType.MEMBERS
        else _period_report(db, project_id, period, report_date)
    )
    content = (
        _pdf_bytes(report, data, project.name)
        if file_format == ExportFormat.PDF
        else _workbook(report, data, project.name)
    )
    filename = f"luno_{report.value.lower()}_raporu.{file_format.value.lower()}"
    media_type = PDF_MEDIA_TYPE if file_format == ExportFormat.PDF else XLSX_MEDIA_TYPE
    return content, media_type, filename
