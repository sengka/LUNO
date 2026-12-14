"""Sprint raporu (sözleşme 11.4 – 11.5): veri toplama, yapay zekâ metni ve Word dosyası.

Kural: Tablolar ve sayılar her zaman bu koddan gelir. Yapay zekâ yalnızca yorum metinlerini
(sonuç, neden açık kaldı, retrospektif, riskler, sıralama, demo) yazar. Model yanıt vermezse
rapor yine üretilir; yorum bölümlerine elle doldurulacağını söyleyen yer tutucu yazılır.

"Hikâye" karşılığı: sprintteki aktif görevlerden üst görevi olmayanlar ya da üst görevi bu
sprintte olmayanlar. Planlanan ve tamamlanan puan, uygulamanın sprint ilerlemesiyle
(sprint_points) aynıdır; böylece rapor ile sprint ekranı aynı sayıları gösterir.
"""

import io
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

from docx import Document
from docx.shared import Cm
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from sqlalchemy.orm import Session

from app.models.enums import ACTIVE_TASK_STATUSES, Priority, ProjectRole, TaskStatus
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.sprint import Sprint
from app.models.task import Task
from app.models.user import User
from app.schemas.sprint_report import (
    MEETING_LABELS,
    MeetingType,
    SprintReportLLMOutput,
    SprintReportMeeting,
    SprintReportRequest,
)
from app.services.sprints import sprint_points

TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "templates" / "sprint_report.docx"

MONTHS = (
    "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
)
STATUS_LABELS = {
    TaskStatus.TODO: "Yapılacak",
    TaskStatus.IN_PROGRESS: "Devam ediyor",
    TaskStatus.REVIEW_TESTING: "İnceleme ve test",
    TaskStatus.DONE: "Tamamlandı",
}
PRIORITY_LABELS = {Priority.YUKSEK: "Yüksek", Priority.ORTA: "Orta", Priority.DUSUK: "Düşük"}
PRIORITY_ORDER = {Priority.YUKSEK: 0, Priority.ORTA: 1, Priority.DUSUK: 2}
ROLE_LABELS = {ProjectRole.YONETICI.value: "Proje yöneticisi", ProjectRole.EKIP_UYESI.value: "Ekip üyesi"}

AI_PLACEHOLDER = "[Yapay zekâ şu an kullanılamıyor; bu bölümü elle doldurun.]"
DEFINITION_OF_DONE = (
    "Tüm alt görevler kapandı, kod çalışıyor ve kabul kriterleri karşılanıyor.",
    "PR açıldı, Proje Yöneticisi veya Scrum Master tarafından onaylanıp develop'a birleştirildi.",
    "İlgili testler yazıldı ve geçiyor; kod API sözleşmesine uygun.",
    "Board'daki kart Done durumunda.",
)
MAX_LIST_ITEMS = 5
MAX_RISKS = 4


# --- Veri ---------------------------------------------------------------------------------------


@dataclass
class StoryRow:
    title: str
    priority: Optional[Priority]
    points: int
    assignee: str
    status: TaskStatus
    subtasks_done: int
    subtasks_total: int
    completed_on: Optional[date] = None


@dataclass
class SprintSummary:
    name: str
    start_date: date
    end_date: date
    planned_points: int
    done_points: int
    capacity_points: Optional[int] = None
    stories: list[StoryRow] = field(default_factory=list)


@dataclass
class SprintReportData:
    project_name: str
    sprint: SprintSummary
    goal: str
    prepared_by: str
    prepared_by_role: str
    team: list[tuple[str, str]]  # (rol, kişi)
    open_tasks: list[StoryRow]
    status_counts: dict[TaskStatus, int]
    previous: list[SprintSummary]
    next_sprint: Optional[SprintSummary]
    is_interim: bool
    today: date


def format_date(value: date) -> str:
    return f"{value.day} {MONTHS[value.month - 1]} {value.year}"


def format_range(start: date, end: date) -> str:
    if start.year == end.year and start.month == end.month:
        return f"{start.day} – {end.day} {MONTHS[end.month - 1]} {end.year}"
    if start.year == end.year:
        return f"{start.day} {MONTHS[start.month - 1]} – {end.day} {MONTHS[end.month - 1]} {end.year}"
    return f"{format_date(start)} – {format_date(end)}"


def format_duration(start: date, end: date) -> str:
    days = (end - start).days + 1
    if days % 7 == 0:
        return f"{days // 7} hafta"
    return f"{days} gün"


def role_label(member: ProjectMember) -> str:
    label = ROLE_LABELS.get(member.project_role, member.project_role)
    technical = (member.technical_role or "").strip()
    # Teknik rol proje rolüyle aynıysa ("Proje Yöneticisi") tekrar yazılmaz.
    if technical and technical.casefold() != label.casefold():
        return f"{label} · {technical}"
    return label


def _status(task: Task) -> TaskStatus:
    return TaskStatus(task.status)


def _priority(task: Task) -> Optional[Priority]:
    return Priority(task.priority) if task.priority else None


def _story_rows(db: Session, sprint: Sprint) -> tuple[list[StoryRow], list[Task]]:
    """Sprintin hikâyeleri (öncelik sırasıyla) ve sprintteki tüm aktif görevler."""
    tasks = (
        db.query(Task)
        .filter(Task.sprint_id == sprint.id, Task.status.in_(ACTIVE_TASK_STATUSES))
        .order_by(Task.id)
        .all()
    )
    in_sprint = {t.id for t in tasks}
    stories = [t for t in tasks if t.parent_id is None or t.parent_id not in in_sprint]
    rows = []
    for task in stories:
        subtasks = [s for s in task.subtasks if s.status in ACTIVE_TASK_STATUSES]
        rows.append(
            StoryRow(
                title=task.title,
                priority=_priority(task),
                points=task.story_points or 0,
                assignee=task.assignee.full_name if task.assignee else "Atanmamış",
                status=_status(task),
                subtasks_done=sum(1 for s in subtasks if s.status == TaskStatus.DONE),
                subtasks_total=len(subtasks),
                completed_on=task.completed_at.date() if task.completed_at else None,
            )
        )
    rows.sort(key=lambda r: (PRIORITY_ORDER.get(r.priority, 3), r.status == TaskStatus.DONE))
    return rows, tasks


def _summary(db: Session, sprint: Sprint, with_stories: bool = False) -> SprintSummary:
    planned, done = sprint_points(db, sprint.id)
    stories = _story_rows(db, sprint)[0] if with_stories else []
    return SprintSummary(
        name=sprint.name,
        start_date=sprint.start_date,
        end_date=sprint.end_date,
        planned_points=planned,
        done_points=done,
        capacity_points=sprint.capacity_points,
        stories=stories,
    )


def team_members(db: Session, project_id: int) -> list[tuple[ProjectMember, User]]:
    """Proje üyeleri: önce yöneticiler, sonra ada göre."""
    rows = (
        db.query(ProjectMember, User)
        .join(User, User.id == ProjectMember.user_id)
        .filter(ProjectMember.project_id == project_id)
        .all()
    )
    rows.sort(key=lambda r: (r[0].project_role != ProjectRole.YONETICI.value, r[1].full_name.lower()))
    return rows


def default_meetings(sprint: Sprint, member_ids: list[int]) -> list[SprintReportMeeting]:
    """Pencerenin hazır değerleri: planlama sprint başında, review ve retrospektif sprint sonunda."""
    return [
        SprintReportMeeting(type=MeetingType.SPRINT_PLANNING, date=sprint.start_date, participant_ids=member_ids),
        SprintReportMeeting(type=MeetingType.SPRINT_REVIEW, date=sprint.end_date, participant_ids=member_ids),
        SprintReportMeeting(type=MeetingType.RETROSPECTIVE, date=sprint.end_date, participant_ids=member_ids),
    ]


def collect_report_data(
    db: Session, sprint: Sprint, user: User, membership: ProjectMember, today: date
) -> SprintReportData:
    project = db.query(Project).filter(Project.id == sprint.project_id).one()
    stories, tasks = _story_rows(db, sprint)
    planned, done = sprint_points(db, sprint.id)

    previous_sprints = (
        db.query(Sprint)
        .filter(Sprint.project_id == sprint.project_id, Sprint.end_date < sprint.start_date)
        .order_by(Sprint.end_date.desc())
        .limit(2)
        .all()
    )
    next_sprint = (
        db.query(Sprint)
        .filter(Sprint.project_id == sprint.project_id, Sprint.start_date > sprint.end_date)
        .order_by(Sprint.start_date)
        .first()
    )

    open_tasks = []
    for task in tasks:
        if task.status == TaskStatus.DONE:
            continue
        open_tasks.append(
            StoryRow(
                title=task.title,
                priority=_priority(task),
                points=task.story_points or 0,
                assignee=task.assignee.full_name if task.assignee else "Atanmamış",
                status=_status(task),
                subtasks_done=0,
                subtasks_total=0,
            )
        )
    open_tasks.sort(key=lambda r: PRIORITY_ORDER.get(r.priority, 3))

    counts = {s: 0 for s in ACTIVE_TASK_STATUSES}
    for task in tasks:
        counts[_status(task)] += 1

    return SprintReportData(
        project_name=project.name,
        sprint=SprintSummary(
            name=sprint.name,
            start_date=sprint.start_date,
            end_date=sprint.end_date,
            planned_points=planned,
            done_points=done,
            capacity_points=sprint.capacity_points,
            stories=stories,
        ),
        goal=(sprint.goal or "").strip(),
        prepared_by=user.full_name,
        prepared_by_role=ROLE_LABELS.get(membership.project_role, membership.project_role),
        team=[(role_label(m), u.full_name) for m, u in team_members(db, sprint.project_id)],
        open_tasks=open_tasks,
        status_counts=counts,
        previous=[_summary(db, s) for s in reversed(previous_sprints)],
        next_sprint=_summary(db, next_sprint, with_stories=True) if next_sprint else None,
        is_interim=today <= sprint.end_date,
        today=today,
    )


# --- Hesaplanan metinler (koddan) ---------------------------------------------------------------


def _done_stories(data: SprintReportData) -> list[StoryRow]:
    return [s for s in data.sprint.stories if s.status == TaskStatus.DONE]


def _high_priority(data: SprintReportData) -> list[StoryRow]:
    return [s for s in data.sprint.stories if s.priority == Priority.YUKSEK]


def _points_by_priority(stories: list[StoryRow]) -> str:
    parts = []
    for priority in (Priority.YUKSEK, Priority.ORTA, Priority.DUSUK):
        total = sum(s.points for s in stories if s.priority == priority)
        if total:
            parts.append(f"{PRIORITY_LABELS[priority]} {total}")
    unset = sum(s.points for s in stories if s.priority is None)
    if unset:
        parts.append(f"öncelik yok {unset}")
    return ", ".join(parts)


def _subtask_progress(stories: list[StoryRow]) -> tuple[int, int]:
    return sum(s.subtasks_done for s in stories), sum(s.subtasks_total for s in stories)


def facts_line(data: SprintReportData) -> str:
    """Sonuç paragrafının sonuna eklenen, koddan hesaplanan cümle."""
    done = _done_stories(data)
    return (
        f"{len(data.sprint.stories)} hikâyeden {len(done)}'i "
        f"({sum(s.points for s in done)} SP) tamamlandı."
    )


def high_priority_summary(data: SprintReportData) -> str:
    high = _high_priority(data)
    if not high:
        return "Bu sprintte yüksek öncelikli görev yok."
    total = sum(s.points for s in high)
    done = [s for s in high if s.status == TaskStatus.DONE]
    open_titles = [s.title for s in high if s.status != TaskStatus.DONE]
    text = f"Yüksek öncelikli {total} SP'nin {sum(s.points for s in done)} SP'si tamamlandı."
    if open_titles:
        text += " Açık kalanlar: " + ", ".join(open_titles) + "."
    else:
        text += " Yüksek öncelikli görevlerin hepsi bu sprintte tamamlandı."
    return text


def llm_input_text(data: SprintReportData, live_env_note: str) -> str:
    """Modele giden sprint verisi. Kişi adları yalnızca görev sorumlusu olarak geçer."""
    s = data.sprint
    lines = [
        f"Proje: {data.project_name}",
        f"Sprint: {s.name} ({format_range(s.start_date, s.end_date)})",
        f"Rapor tarihi: {format_date(data.today)}"
        + (" (sprint henüz bitmedi; ara rapor)" if data.is_interim else ""),
        f"Sprint hedefi: {data.goal or '(yazılmamış)'}",
        f"Planlanan puan: {s.planned_points} SP; tamamlanan puan: {s.done_points} SP"
        + (f"; kapasite: {s.capacity_points} SP" if s.capacity_points else ""),
        "Hikâyeler (başlık | öncelik | SP | sorumlu | durum | alt görev):",
    ]
    for r in s.stories:
        lines.append(
            f"- {r.title} | {PRIORITY_LABELS.get(r.priority, 'yok')} | {r.points} | {r.assignee} | "
            f"{STATUS_LABELS[r.status]} | {r.subtasks_done}/{r.subtasks_total}"
        )
    if not s.stories:
        lines.append("- (sprintte görev yok)")
    counts = ", ".join(f"{STATUS_LABELS[k]} {v}" for k, v in data.status_counts.items())
    lines.append(f"Sprintteki görev sayıları: {counts}")
    if data.previous:
        lines.append(
            "Önceki sprintlerde tamamlanan puan: "
            + ", ".join(f"{p.name} {p.done_points} SP" for p in data.previous)
        )
    if data.next_sprint:
        n = data.next_sprint
        lines.append(f"Sonraki sprint: {n.name} ({format_range(n.start_date, n.end_date)}), planlanan {n.planned_points} SP")
        for r in n.stories:
            lines.append(f"- {r.title} | {PRIORITY_LABELS.get(r.priority, 'yok')} | {r.points} SP | {r.assignee}")
    else:
        lines.append("Sonraki sprint henüz oluşturulmadı.")
    if live_env_note:
        lines.append(f"Yöneticinin canlı ortam notu: {live_env_note}")
    return "\n".join(lines)


SPRINT_REPORT_INSTRUCTIONS = (
    "Sen bir Scrum ekibinin sprint raporunu yazan asistansın. Sana bir sprintin verileri verilecek. "
    "Raporun yorum bölümlerini kısa, resmî ve Türkçe yaz. Kurallar: Yalnızca verilen veriyi kullan; "
    "PR, toplantı, kişi, tarih veya sayı uydurma. Bir sayı yazacaksan verideki sayıyı aynen kullan. "
    "Her liste en fazla 5 madde, riskler en fazla 4 satır olsun; her madde tek cümle. "
    "Veri yetmiyorsa ilgili alanı boş bırak. Yöneticinin canlı ortam notu yoksa live_env boş olsun. "
    "Alanlar: summary = sprint hedefine ulaşıldı mı (Ulaşıldı / Kısmen ulaşıldı / Ulaşılamadı ile başla), "
    "2-3 cümle; open_reasons = bitmeyen görevlerin neden açık kaldığı, 2-3 cümle; "
    "live_env = yöneticinin canlı ortam notunun rapor diliyle 1-3 cümlelik hâli; "
    "retro.went_well, retro.to_improve, retro.actions = retrospektif maddeleri; "
    "risks = risk, etki ve önlem; next_order = sonraki sprintin başında, ortasında ve sonunda "
    "yapılacaklar (her biri 1 cümle); demo = sonraki sprint sonunda gösterilecek senaryo, 2-3 cümle. "
    'Yalnızca şu biçimde JSON döndür: {"summary": "...", "open_reasons": "...", "live_env": "...", '
    '"retro": {"went_well": ["..."], "to_improve": ["..."], "actions": ["..."]}, '
    '"risks": [{"risk": "...", "impact": "...", "mitigation": "..."}], '
    '"next_order": {"start": "...", "middle": "...", "end": "..."}, "demo": "..."}'
)


# --- Word --------------------------------------------------------------------------------------

BULLET_NUM_ID = "2"  # Şablondaki madde işaretli liste
NUMBERED_NUM_ID = "5"  # Şablondaki numaralı liste (10.3)
HEADER_FILL = "F2F2F2"


class _Writer:
    def __init__(self):
        self.doc = Document(str(TEMPLATE_PATH))
        body = self.doc.element.body
        # Şablonun içeriği silinir; stiller, liste tanımları ve sayfa düzeni kalır.
        for child in list(body):
            if child.tag != qn("w:sectPr"):
                body.remove(child)

    def heading(self, text: str, level: int) -> None:
        self.doc.add_paragraph(text, style=f"Heading {level}")

    def para(self, text: str, bold_prefix: str = "") -> None:
        p = self.doc.add_paragraph()
        if bold_prefix:
            p.add_run(bold_prefix).bold = True
        p.add_run(text)

    def _list_item(self, num_id: str, text: str, bold_prefix: str = "") -> None:
        p = self.doc.add_paragraph(style="List Paragraph")
        num_pr = OxmlElement("w:numPr")
        for tag, value in (("w:ilvl", "0"), ("w:numId", num_id)):
            el = OxmlElement(tag)
            el.set(qn("w:val"), value)
            num_pr.append(el)
        p._p.get_or_add_pPr().append(num_pr)
        if bold_prefix:
            p.add_run(bold_prefix + " ").bold = True
        p.add_run(text)

    def bullets(self, items: list[str], checkbox: bool = False) -> None:
        for item in items:
            self._list_item(BULLET_NUM_ID, ("☐ " if checkbox else "") + item)

    def numbered(self, items: list[tuple[str, str]]) -> None:
        for label, text in items:
            self._list_item(NUMBERED_NUM_ID, text, bold_prefix=label)

    def table(self, header: list[str], rows: list[list[str]], widths: Optional[list[float]] = None) -> None:
        """widths: sütun genişlikleri (cm); verilmezse sütunlar eşit bölünür."""
        table = self.doc.add_table(rows=1, cols=len(header))
        table.style = "Table Grid"
        for cell, text in zip(table.rows[0].cells, header):
            cell.text = ""
            cell.paragraphs[0].add_run(text).bold = True
            shading = OxmlElement("w:shd")
            shading.set(qn("w:val"), "clear")
            shading.set(qn("w:color"), "auto")
            shading.set(qn("w:fill"), HEADER_FILL)
            cell._tc.get_or_add_tcPr().append(shading)
        for row in rows:
            cells = table.add_row().cells
            for cell, text in zip(cells, row):
                cell.text = text
        if widths:
            table.autofit = False
            for column, width in zip(table.columns, widths):
                column.width = Cm(width)  # LibreOffice sütun tanımına (tblGrid) bakar
            for row in table.rows:
                for cell, width in zip(row.cells, widths):
                    cell.width = Cm(width)
        self.doc.add_paragraph()

    def bytes(self) -> bytes:
        buffer = io.BytesIO()
        self.doc.save(buffer)
        return buffer.getvalue()


def _clip(items: list[str], limit: int = MAX_LIST_ITEMS) -> list[str]:
    return [i.strip() for i in items if i and i.strip()][:limit]


def _text_or_placeholder(text: str, ai_ok: bool, empty: str = "Bu bölüm için veri yok.") -> str:
    if not ai_ok:
        return AI_PLACEHOLDER
    return text.strip() or empty


def _subtasks(row: StoryRow) -> str:
    return f"{row.subtasks_done} / {row.subtasks_total}" if row.subtasks_total else "—"


def build_report_docx(
    data: SprintReportData,
    request: SprintReportRequest,
    member_names: dict[int, str],
    ai: Optional[SprintReportLLMOutput],
) -> bytes:
    ai_ok = ai is not None
    ai = ai or SprintReportLLMOutput()
    s = data.sprint
    w = _Writer()

    title = f"{s.name} Raporu" + (" (ara rapor)" if data.is_interim else "")
    w.heading(title, 1)
    if data.is_interim:
        w.para(f"Sprint henüz bitmedi; rapor {format_date(data.today)} tarihindeki durumu gösterir.")
    w.table(
        ["Alan", "Değer"],
        [
            ["Proje", data.project_name],
            ["Sprint", s.name],
            ["Tarih", format_range(s.start_date, s.end_date)],
            ["Süre", format_duration(s.start_date, s.end_date)],
            ["Hazırlayan", f"{data.prepared_by} ({data.prepared_by_role})"],
            ["Ekip", f"{len(data.team)} kişi"],
        ],
        widths=[4, 12.5],
    )

    w.heading("Ekip", 2)
    w.table(
        ["#", "Rol", "Kişi"],
        [[str(i), role, name] for i, (role, name) in enumerate(data.team, 1)],
        widths=[1.2, 9.3, 6],
    )

    # 1. Sprint hedefi
    w.heading("1. Sprint hedefi", 2)
    w.para(data.goal or "Sprint hedefi yazılmamış.")
    summary = _text_or_placeholder(ai.summary, ai_ok)
    w.para(f"{summary} {facts_line(data)}", bold_prefix="Sonuç: ")

    # 2. Tamamlanan çıktılar
    w.heading("2. Tamamlanan çıktılar", 2)
    w.heading("2.1 Kullanıcı hikâyeleri", 3)
    if s.stories:
        w.table(
            ["Kullanıcı hikâyesi", "Öncelik", "SP", "Sorumlu", "Durum", "Alt görev"],
            [
                [r.title, PRIORITY_LABELS.get(r.priority, "—"), str(r.points), r.assignee,
                 STATUS_LABELS[r.status], _subtasks(r)]
                for r in s.stories
            ],
            widths=[5, 1.8, 1.1, 3.3, 3, 2.3],
        )
        by_priority = _points_by_priority(s.stories)
        w.para(
            f"Planlanan toplam iş yükü {s.planned_points} story point"
            + (f" ({by_priority})" if by_priority else "")
            + ". Sorumlular LUNO'daki görev atamalarından alınmıştır."
        )
    else:
        w.para("Bu sprinte görev eklenmemiş.")

    # 3. Yüksek öncelikli görevler
    w.heading("3. Yüksek öncelikli görevler", 2)
    high = _high_priority(data)
    if high:
        w.table(
            ["Görev", "SP", "Alt görev", "Durum"],
            [[r.title, str(r.points), _subtasks(r), STATUS_LABELS[r.status]] for r in high],
            widths=[8.5, 1.5, 2.5, 4],
        )
    w.para(high_priority_summary(data), bold_prefix="Sonuç: ")

    # 4. Tamamlanmayan / devreden işler
    w.heading("4. Tamamlanmayan / devreden işler", 2)
    if data.open_tasks:
        target = f"{data.next_sprint.name}" if data.next_sprint else "Sonraki sprintte planlanacak"
        w.table(
            ["İş", "Sorumlu", "Durum", "Yeni hedef"],
            [[r.title, r.assignee, STATUS_LABELS[r.status], target] for r in data.open_tasks],
            widths=[6.5, 3.5, 3, 3.5],
        )
        w.heading("4.1 Hikâyeler neden açık kaldı", 3)
        w.para(_text_or_placeholder(ai.open_reasons, ai_ok))
    else:
        w.para("Bu sprintte açık kalan iş yok.")
    if request.live_env_note:
        w.heading("4.2 Canlı ortam", 3)
        w.para(ai.live_env.strip() if ai_ok and ai.live_env.strip() else request.live_env_note)

    # 6. Sprint metrikleri (5. Ek çıktılar GitHub bilgisi olduğu için rapora alınmaz)
    w.heading("5. Sprint metrikleri", 2)
    done_stories = _done_stories(data)
    sub_done, sub_total = _subtask_progress(s.stories)
    velocity = f"{s.done_points} SP"
    if data.previous:
        velocity += ". Önceki sprintler: " + ", ".join(f"{p.name} için {p.done_points} SP" for p in data.previous)
    counts = data.status_counts
    not_done = sum(v for k, v in counts.items() if k != TaskStatus.DONE)
    metrics = [
        ["Planlanan story point", f"{s.planned_points} SP" + (f" (kapasite {s.capacity_points} SP)" if s.capacity_points else "")],
        ["Tamamlanan story point / velocity", velocity],
        ["Done hikâye sayısı", f"{len(done_stories)} / {len(s.stories)}"],
        ["Hikâye alt görev ilerlemesi",
         f"{sub_done} / {sub_total} alt görev (%{round(sub_done / sub_total * 100)})" if sub_total else "Alt görev yok"],
        ["Görev sayıları", f"{counts[TaskStatus.DONE]} tamamlandı · {not_done} tamamlanmadı "
         f"({counts[TaskStatus.IN_PROGRESS]} devam ediyor, {counts[TaskStatus.REVIEW_TESTING]} inceleme ve testte, "
         f"{counts[TaskStatus.TODO]} yapılacak)"],
    ]
    w.table(["Metrik", "Değer"], metrics, widths=[5.5, 11])
    w.para("Velocity yalnızca Done durumundaki görevlerin puanıyla hesaplanır.")

    # 7. Toplantılar
    w.heading("6. Yapılan toplantılar", 2)
    order = {t: i for i, t in enumerate(MeetingType)}
    meeting_rows = []
    for m in sorted(request.meetings, key=lambda m: order[m.type]):
        names = ", ".join(member_names[i] for i in m.participant_ids)
        notes = m.notes or ("Aşağıda (bölüm 7)" if m.type == MeetingType.RETROSPECTIVE else "—")
        meeting_rows.append([MEETING_LABELS[m.type], format_date(m.date), names, notes])
    w.table(["Toplantı", "Tarih", "Katılım", "Notlar"], meeting_rows, widths=[3.2, 3, 5.3, 5])

    # 8. Retrospektif
    w.heading("7. Retrospektif", 2)
    for heading_text, items, checkbox in (
        ("İyi gidenler", ai.retro.went_well, False),
        ("Geliştirilmesi gerekenler", ai.retro.to_improve, False),
        ("Sonraki sprint için aksiyonlar", ai.retro.actions, True),
    ):
        w.heading(heading_text, 3)
        clipped = _clip(items)
        if not ai_ok:
            w.para(AI_PLACEHOLDER)
        elif clipped:
            w.bullets(clipped, checkbox=checkbox)
        else:
            w.para("Bu bölüm için veri yok.")

    # 9. Riskler
    w.heading("8. Riskler", 2)
    risks = [r for r in ai.risks if r.risk.strip()][:MAX_RISKS]
    if not ai_ok:
        w.para(AI_PLACEHOLDER)
    elif risks:
        w.table(["Risk", "Etki", "Önlem"], [[r.risk, r.impact, r.mitigation] for r in risks])
    else:
        w.para("Belirgin bir risk görülmedi.")

    # 10. Sonraki sprint planı
    n = data.next_sprint
    w.heading(f"9. {n.name} planı" if n else "9. Sonraki sprint planı", 2)
    if n:
        open_points = sum(r.points for r in data.open_tasks)
        last_velocity = s.done_points
        planned_line = f"{n.planned_points} SP"
        if n.capacity_points:
            planned_line += f" (kapasite {n.capacity_points} SP)"
        planned_line += f". Bu sprintin velocity'si {last_velocity} SP; bu sprintten açık kalan işler {open_points} SP."
        w.table(
            ["Alan", "Değer"],
            [["Sprint", n.name], ["Tarih", format_range(n.start_date, n.end_date)], ["Planlanan story point", planned_line]],
            widths=[4, 12.5],
        )
        w.heading("9.1 Görevler", 3)
        if n.stories:
            w.table(
                ["Görev", "Öncelik", "SP", "Sorumlu"],
                [[r.title, PRIORITY_LABELS.get(r.priority, "—"), str(r.points), r.assignee] for r in n.stories],
                widths=[7.5, 2.5, 1.5, 5],
            )
        else:
            w.para("Sonraki sprinte henüz görev eklenmemiş.")
    else:
        w.para("Sonraki sprint henüz oluşturulmadı. Açık kalan işler sonraki sprint oluşturulurken planlanmalıdır.")

    w.heading("9.2 Sıralama ve bağımlılıklar", 3)
    if not ai_ok:
        w.para(AI_PLACEHOLDER)
    else:
        steps = [
            (label, text.strip())
            for label, text in (
                ("Sprint başında:", ai.next_order.start),
                ("Sprint ortasında:", ai.next_order.middle),
                ("Son günlerde:", ai.next_order.end),
            )
            if text.strip()
        ]
        if steps:
            w.numbered(steps)
        else:
            w.para("Bu bölüm için veri yok.")

    w.heading("9.3 Sprint sonunda beklenen demo", 3)
    w.para(_text_or_placeholder(ai.demo, ai_ok))

    w.heading("9.4 Bitti tanımı", 3)
    w.bullets(list(DEFINITION_OF_DONE))

    w.doc.core_properties.title = title
    w.doc.core_properties.author = data.prepared_by
    w.doc.core_properties.comments = ""
    return w.bytes()
