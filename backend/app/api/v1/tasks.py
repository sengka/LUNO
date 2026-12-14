from datetime import date, datetime, timezone
from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response, status
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User, SystemRole
from app.models.project import Project
from app.models.task import Task
from app.models.label import Label
from app.models.project_member import ProjectMember
from app.models.enums import (
    ACTIVE_TASK_STATUSES,
    NotificationType,
    Priority,
    RiskLevel,
    TaskStatus,
)
from app.models.notification import Notification
from app.schemas.task import (
    TaskCreateRequest,
    TaskUpdateRequest,
    TaskLabel,
    TaskStatusUpdateRequest,
    TaskAssigneeUpdateRequest,
    TaskApproveRequest,
    TaskRejectRequest,
    TaskDependencyRequest,
    TaskResponse,
    TaskListResponse,
    BoardColumn,
    BoardResponse,
    CalendarEvent,
    CalendarResponse,
    GanttProjectSummary,
    GanttItem,
    GanttResponse,
)
from app.services.capacity import ensure_assignment_capacity
from app.services.dependencies import add_dependency, remove_dependency
from app.services.ordering import move_task
from app.services.tasks import create_task, priority_rank
from app.services.email import get_email_service
from app.services.notification_delivery import add_in_app_notification, queue_task_assignment_email
from app.services.sprints import validate_sprint_for_project
from app.services.risk import (
    RISKABLE_STATUSES,
    calculate_risk_level,
    levels_at_or_above,
    load_open_task_counts,
    risk_sort_key,
)
from app.schemas.project import UserSummary
from app.core.exceptions import (
    CustomAPIException,
    InvalidDateRangeException,
    ProjectAccessDeniedException,
    ProjectNotFoundException,
    TaskNotFoundException,
    TaskNotActiveException,
    TaskNotPendingException,
    NotTaskAssigneeException,
    AssigneeNotMemberException,
    ForbiddenException,
)
from app.api.deps import get_current_user
from app.core.pagination import MAX_PAGE

router = APIRouter(tags=["Görevler"])


def _preserve_legacy_completion_time(task: Task) -> None:
    # Eski kayıtlarda gerçek bitiş geçmişi yok; ilk düzenlemede mevcut tahmini koru.
    if task.status == TaskStatus.DONE and task.completed_at is None:
        task.completed_at = task.updated_at



def _user_summary(user: User | None) -> UserSummary | None:
    if user is None:
        return None
    return UserSummary(id=user.id, full_name=user.full_name, avatar_url=user.avatar_url)


def _validation_error(field: str, message: str) -> CustomAPIException:
    return CustomAPIException(
        status_code=422,
        code="VALIDATION_ERROR",
        message="Lütfen hatalı alanları düzeltin.",
        fields={field: message},
    )


def _parse_status_filter(raw: str | None) -> list[str]:
    """`status` parametresini ayrıştırır (6.1). Geçersiz değerde 422 VALIDATION_ERROR."""
    if not raw:
        return []
    values = [value.strip().upper() for value in raw.split(",") if value.strip()]
    allowed = {status_value.value for status_value in TaskStatus}
    invalid = [value for value in values if value not in allowed]
    if invalid:
        raise _validation_error(
            "status",
            f"Geçersiz durum: {', '.join(invalid)}. Geçerli değerler: {', '.join(sorted(allowed))}.",
        )
    return values


def _parse_priority_filter(raw: str | None) -> list[str]:
    """`priority` parametresini ayrıştırır (6.1); virgülle birden fazla değer kabul eder."""
    if not raw:
        return []
    values = [value.strip().upper() for value in raw.split(",") if value.strip()]
    allowed = {priority.value for priority in Priority}
    invalid = [value for value in values if value not in allowed]
    if invalid:
        raise _validation_error(
            "priority",
            f"Geçersiz öncelik: {', '.join(invalid)}. Geçerli değerler: {', '.join(sorted(allowed))}.",
        )
    return values


def _turkish_lower(text: str) -> str:
    return text.replace("I", "ı").replace("İ", "i").lower()


def _turkish_upper(text: str) -> str:
    return text.replace("ı", "I").replace("i", "İ").upper()


def _like_escape(text: str) -> str:
    """LIKE joker karakterlerini kaçırır: kullanıcının yazdığı % ve _ düz metin sayılır."""
    return text.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")


def _title_search_filter(raw: str):
    """Görev adında büyük/küçük harf duyarsız kısmi arama koşulu (FR-041).

    - Kullanıcının yazdığı `%` ve `_` joker değil düz metindir; aksi hâlde "%" aramak
      bütün görevleri getirirdi.
    - `ILIKE` yalnızca ASCII harfleri katlar (SQLite'ta Türkçe harfler hiç katlanmaz),
      bu yüzden terimin Türkçe küçük ve büyük harfli biçimleri de aranır: "GİRİŞ"
      yazan da "Giriş ekranı" görevini bulur.
    """
    term = raw.strip()
    variants = {term, _turkish_lower(term), _turkish_upper(term)}
    return or_(
        *[
            Task.title.ilike(f"%{_like_escape(variant)}%", escape="\\")
            for variant in sorted(variants)
        ]
    )


def _risk_level_value(
    task: Task,
    *,
    open_task_counts: dict[tuple[int, int], int] | None = None,
    today: date | None = None,
) -> str | None:
    level = calculate_risk_level(task, today=today, open_task_counts=open_task_counts)
    return level.value if level is not None else None


def build_task_response(
    task: Task,
    *,
    open_task_counts: dict[tuple[int, int], int] | None = None,
    today: date | None = None,
) -> TaskResponse:
    """Task modelini sözleşme 2. bölümdeki Task nesnesine çevirir.

    risk_level her istekte hesaplanır, veritabanına yazılmaz (bölüm 12.1, FR-070 – FR-072).
    Çok görev dönen uç noktalar, her görev için ayrı sorgu atılmasın diye
    `load_open_task_counts` çıktısını `open_task_counts` ile geçirir.
    """
    # Alt görev sayıları yalnızca aktif alt görevleri sayar (sözleşme 1.3, #219-5):
    # onay bekleyen ve reddedilen alt görevler ilerlemeyi düşürmez.
    subtasks = [st for st in (task.subtasks or []) if st.status in ACTIVE_TASK_STATUSES]
    return TaskResponse(
        id=task.id,
        project_id=task.project_id,
        parent_id=task.parent_id,
        title=task.title,
        description=task.description,
        status=task.status.value,
        priority=task.priority.value if task.priority else None,
        story_points=task.story_points,
        start_date=task.start_date,
        due_date=task.due_date,
        assignee=_user_summary(task.assignee),
        created_by=_user_summary(task.created_by),
        sprint_id=task.sprint_id,
        position=task.position,
        labels=[TaskLabel.model_validate(label) for label in task.labels],
        subtask_count=len(subtasks),
        subtask_done_count=sum(1 for st in subtasks if st.status == TaskStatus.DONE),
        depends_on=[dependency.id for dependency in task.depends_on_tasks],
        risk_level=_risk_level_value(task, open_task_counts=open_task_counts, today=today),
        comment_count=len(task.comments) if hasattr(task, "comments") and task.comments is not None else 0,
        file_count=len(task.files) if task.files is not None else 0,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


@router.post(
    "/projects/{project_id}/tasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Görev oluştur (US-011 / 6.2)",
)
def create_project_task(
    project_id: int,
    task_in: TaskCreateRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    email_service=Depends(get_email_service),
):
    """
    Projeye yeni görev ekler (US-011, US-030, FR-024 – FR-026, sözleşme 6.2).
    Erişim: Proje üyesi (FR-013).
    - Proje yoksa 404 PROJECT_NOT_FOUND
    - Proje üyesi değilse 403 PROJECT_ACCESS_DENIED
    - Yönetici oluşturursa görev TODO olarak kaydedilir.
    - Ekip üyesi oluşturursa görev önerisidir (US-030): ONAY_BEKLIYOR olarak kaydedilir,
      assignee_id yok sayılır (kapasite kontrolü de yapılmaz) ve projenin yöneticilerine
      TASK_PENDING_APPROVAL bildirimi gider. Kurallar app/services/tasks.create_task içindedir.
    """
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise ProjectNotFoundException()

    member = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == current_user.id)
        .first()
    )
    if not member:
        raise ProjectAccessDeniedException()

    task = create_task(db, project_id, task_in, current_user, parent=None)
    queue_task_assignment_email(background_tasks, db, task, current_user, email_service)
    return build_task_response(task)


@router.get(
    "/projects/{project_id}/tasks",
    response_model=TaskListResponse,
    status_code=status.HTTP_200_OK,
    summary="Görevleri listele ve filtrele (US-011 / 6.1)",
)
def list_project_tasks(
    project_id: int,
    search: Optional[str] = Query(None, description="Görev adında arama"),
    assignee_id: Optional[int] = Query(None, description="Atanan kişi"),
    status: Optional[str] = Query(None, description="Durum (virgülle birden fazla: TODO,IN_PROGRESS)"),
    priority: Optional[str] = Query(None, description="Öncelik (virgülle birden fazla: ORTA,YUKSEK)"),
    label_id: Optional[int] = Query(None, description="Etiket"),
    sprint_id: Optional[int] = Query(None, description="Sprint"),
    parent_id: Optional[int] = Query(None, description="Alt görevler için ana görev id'si"),
    include_pending: bool = Query(False, description="Onay bekleyen ve reddedilen görevleri de getir"),
    page: int = Query(1, ge=1, le=MAX_PAGE, description="Sayfa numarası"),
    limit: int = Query(10, ge=1, le=100, description="Sayfa boyutu"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Projenin görevlerini listeler (US-011, US-034, FR-041, sözleşme 6.1).
    Erişim: Proje üyesi (FR-013).
    - Proje yoksa 404 PROJECT_NOT_FOUND
    - Proje üyesi değilse 403 PROJECT_ACCESS_DENIED
    - parent_id verilmezse sadece ana görevler döner.
    - include_pending false ise ONAY_BEKLIYOR ve REDDEDILDI görevler filtrelenir; ancak
      status açıkça verilmişse o filtre geçerlidir (US-034).
    - Geçersiz status veya priority değerinde 422 VALIDATION_ERROR.
    - search görev adında kısmi arama yapar; % ve _ düz metin sayılır.
    - Sıralama: alt görevlerde (parent_id verilmişse) önceliğe göre yüksekten düşüğe,
      önceliği olmayan en sonda (US-046); ana görevlerde en yeniden eskiye.
    """
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise ProjectNotFoundException()

    member = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == current_user.id)
        .first()
    )
    if not member:
        raise ProjectAccessDeniedException()

    query = db.query(Task).filter(Task.project_id == project_id)

    if parent_id is not None:
        query = query.filter(Task.parent_id == parent_id)
    else:
        query = query.filter(Task.parent_id.is_(None))

    status_filter = _parse_status_filter(status)
    priority_filter = _parse_priority_filter(priority)

    if status_filter:
        # Durum açıkça istenmişse o filtre geçerlidir: "Onay bekliyor" filtresi
        # include_pending gönderilmese de çalışır (US-034, FR-041).
        query = query.filter(Task.status.in_(status_filter))
    elif not include_pending:
        query = query.filter(
            Task.status.notin_([TaskStatus.ONAY_BEKLIYOR, TaskStatus.REDDEDILDI])
        )

    if search and search.strip():
        query = query.filter(_title_search_filter(search))

    if assignee_id is not None:
        query = query.filter(Task.assignee_id == assignee_id)

    if priority_filter:
        query = query.filter(Task.priority.in_(priority_filter))

    if sprint_id is not None:
        query = query.filter(Task.sprint_id == sprint_id)

    if label_id is not None:
        query = query.filter(Task.labels.any(Label.id == label_id))

    total = query.count()
    # Alt görev listesi önceliğe göre sıralanır (US-046, FR-039): yüksek önce, önceliği
    # olmayan en sonda; eşitlikte eklenme sırası. Ana görev listesi en yeniden eskiye kalır.
    order = (
        [priority_rank().desc(), Task.id.asc()]
        if parent_id is not None
        else [Task.id.desc()]
    )
    tasks = query.order_by(*order).offset((page - 1) * limit).limit(limit).all()

    open_task_counts = load_open_task_counts(db, tasks)
    return TaskListResponse(
        items=[build_task_response(t, open_task_counts=open_task_counts) for t in tasks],
        total=total,
        page=page,
        limit=limit,
    )


@router.get(
    "/projects/{project_id}/board",
    response_model=BoardResponse,
    status_code=status.HTTP_200_OK,
    summary="Kanban panosu (US-015 / 7.1)",
)
def get_project_board(
    project_id: int,
    sprint_id: Optional[int] = Query(None, description="Sprint id'si"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Projenin Kanban panosunu döner (US-015, FR-042, sözleşme 7.1).
    Erişim: Proje üyesi (FR-013).
    - Proje yoksa 404 PROJECT_NOT_FOUND
    - Proje üyesi değilse 403 PROJECT_ACCESS_DENIED
    - Yalnızca aktif ana görevler döner (TODO, IN_PROGRESS, REVIEW_TESTING, DONE).
    - 4 sütun her zaman tanımlı sırada döner (TODO, IN_PROGRESS, REVIEW_TESTING, DONE).
    - Sütundaki kartlar position alanına göre sıralanır (#188); 6.5 ile değiştirilir.
    """
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise ProjectNotFoundException()

    member = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == current_user.id)
        .first()
    )
    if not member:
        raise ProjectAccessDeniedException()

    active_statuses = [
        TaskStatus.TODO,
        TaskStatus.IN_PROGRESS,
        TaskStatus.REVIEW_TESTING,
        TaskStatus.DONE,
    ]

    query = db.query(Task).filter(
        Task.project_id == project_id,
        Task.parent_id.is_(None),
        Task.status.in_(active_statuses),
    )

    if sprint_id is not None:
        query = query.filter(Task.sprint_id == sprint_id)

    # Sütun içi sıra position alanında tutulur (#188, FR-042); eşitlikte eklenme sırası.
    tasks = query.order_by(Task.position.asc(), Task.id.asc()).all()

    open_task_counts = load_open_task_counts(db, tasks)
    tasks_by_status = {s.value: [] for s in active_statuses}
    for t in tasks:
        tasks_by_status[t.status.value].append(
            build_task_response(t, open_task_counts=open_task_counts)
        )

    columns = [
        BoardColumn(status=s.value, tasks=tasks_by_status[s.value])
        for s in active_statuses
    ]

    return BoardResponse(columns=columns)


@router.get(
    "/projects/{project_id}/calendar",
    response_model=CalendarResponse,
    status_code=status.HTTP_200_OK,
    summary="Takvim görünümü (US-016 / 7.2)",
)
def get_project_calendar(
    project_id: int,
    from_date: date = Query(..., alias="from", description="Başlangıç tarihi (YYYY-MM-DD)"),
    to_date: date = Query(..., alias="to", description="Bitiş tarihi (YYYY-MM-DD)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Proje takvim etkinliklerini döner (US-016, FR-044, sözleşme 7.2).
    Erişim: Proje üyesi (FR-013).
    - Proje yoksa 404 PROJECT_NOT_FOUND
    - Proje üyesi değilse 403 PROJECT_ACCESS_DENIED
    - to < from ise 400 INVALID_DATE_RANGE ("Bitiş tarihi başlangıç tarihinden önce olamaz.")
    - (to - from).days > 93 ise 400 INVALID_DATE_RANGE ("Tarih aralığı en fazla 93 gün olabilir.")
    - Yalnızca aktif görevler döner (TODO, IN_PROGRESS, REVIEW_TESTING, DONE).
    - Başlangıç veya teslim tarihi bu aralıkta olan görevler listelenir.
    """
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise ProjectNotFoundException()

    member = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == current_user.id)
        .first()
    )
    if not member:
        raise ProjectAccessDeniedException()

    if to_date < from_date:
        raise InvalidDateRangeException("Bitiş tarihi başlangıç tarihinden önce olamaz.")

    if (to_date - from_date).days > 93:
        raise InvalidDateRangeException("Tarih aralığı en fazla 93 gün olabilir.")

    active_statuses = [
        TaskStatus.TODO,
        TaskStatus.IN_PROGRESS,
        TaskStatus.REVIEW_TESTING,
        TaskStatus.DONE,
    ]

    date_filter = or_(
        and_(Task.start_date.isnot(None), Task.start_date >= from_date, Task.start_date <= to_date),
        and_(Task.due_date.isnot(None), Task.due_date >= from_date, Task.due_date <= to_date),
        and_(Task.start_date.isnot(None), Task.due_date.isnot(None), Task.start_date <= from_date, Task.due_date >= to_date),
    )

    tasks = (
        db.query(Task)
        .filter(
            Task.project_id == project_id,
            Task.status.in_(active_statuses),
            date_filter,
        )
        .order_by(Task.start_date.asc().nulls_last(), Task.due_date.asc().nulls_last(), Task.id.asc())
        .all()
    )

    events = [
        CalendarEvent(
            task_id=t.id,
            title=t.title,
            start_date=t.start_date,
            due_date=t.due_date,
            status=t.status.value,
            assignee=_user_summary(t.assignee),
        )
        for t in tasks
    ]

    return CalendarResponse(events=events)


@router.get(
    "/projects/{project_id}/gantt",
    response_model=GanttResponse,
    status_code=status.HTTP_200_OK,
    summary="Gantt şeması (US-017 / 7.3)",
)
def get_project_gantt(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Proje Gantt şeması verilerini döner (US-017, FR-045, sözleşme 7.3).
    Erişim: Proje üyesi (FR-013).
    - Proje yoksa 404 PROJECT_NOT_FOUND
    - Proje üyesi değilse 403 PROJECT_ACCESS_DENIED
    - Yalnızca başlangıç ve teslim tarihi olan aktif görevler (TODO, IN_PROGRESS, REVIEW_TESTING, DONE) döner.
    - Alt görevler de döner.
    - progress_percent: Alt görevi varsa tamamlanan alt görev oranı; yoksa DONE ise 100.0, değilse 0.0.
    - depends_on: Görevin beklediği görevlerin id listesi (US-047, FR-040).
    """
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise ProjectNotFoundException()

    member = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == current_user.id)
        .first()
    )
    if not member:
        raise ProjectAccessDeniedException()

    active_statuses = [
        TaskStatus.TODO,
        TaskStatus.IN_PROGRESS,
        TaskStatus.REVIEW_TESTING,
        TaskStatus.DONE,
    ]

    tasks = (
        db.query(Task)
        .filter(
            Task.project_id == project_id,
            Task.status.in_(active_statuses),
            Task.start_date.isnot(None),
            Task.due_date.isnot(None),
        )
        .order_by(Task.start_date.asc(), Task.due_date.asc(), Task.id.asc())
        .all()
    )

    items = []
    for t in tasks:
        subtasks = t.subtasks or []
        if subtasks:
            done_count = sum(1 for st in subtasks if st.status == TaskStatus.DONE)
            progress = round((done_count / len(subtasks)) * 100, 1)
        else:
            progress = 100.0 if t.status == TaskStatus.DONE else 0.0

        items.append(
            GanttItem(
                task_id=t.id,
                title=t.title,
                start_date=t.start_date,
                due_date=t.due_date,
                progress_percent=progress,
                status=t.status.value,
                parent_id=t.parent_id,
                depends_on=[dependency.id for dependency in t.depends_on_tasks],
            )
        )

    return GanttResponse(
        project=GanttProjectSummary(
            start_date=project.start_date,
            end_date=project.end_date,
        ),
        items=items,
    )


@router.get(
    "/projects/{project_id}/risks",
    response_model=list[TaskResponse],
    status_code=status.HTTP_200_OK,
    summary="Riskli görevler (US-024 / 12.2)",
)
def list_project_risks(
    project_id: int,
    level: RiskLevel = Query(
        RiskLevel.DUSUK,
        description="En düşük risk seviyesi (DUSUK, ORTA, YUKSEK); bu seviye ve üstü döner",
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Projenin riskli görevlerini döner (US-024, FR-070, FR-071, sözleşme 12.2).
    Erişim: Proje üyesi (FR-013).
    - Proje yoksa 404 PROJECT_NOT_FOUND
    - Proje üyesi değilse 403 PROJECT_ACCESS_DENIED
    - `level` geçersizse 422 VALIDATION_ERROR
    - Risk seviyesi istenen seviyede veya üstünde olan görevler döner; en riskliden aza,
      aynı seviyede teslim tarihi yakın olan önce.
    - DONE görevlerin riski yoktur (FR-072), onay bekleyen ve reddedilen görevler listelenmez.
    - Alt görevler de kendi riskleriyle listelenir.
    """
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise ProjectNotFoundException()

    member = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == current_user.id)
        .first()
    )
    if not member:
        raise ProjectAccessDeniedException()

    candidates = (
        db.query(Task)
        .filter(
            Task.project_id == project_id,
            Task.status.in_(RISKABLE_STATUSES),
            Task.due_date.isnot(None),
        )
        .all()
    )

    open_task_counts = load_open_task_counts(db, candidates)
    wanted = levels_at_or_above(level)
    risky = []
    for task in candidates:
        task_level = calculate_risk_level(task, open_task_counts=open_task_counts)
        if task_level in wanted:
            risky.append((task, task_level))

    risky.sort(key=lambda pair: risk_sort_key(*pair))
    return [
        build_task_response(task, open_task_counts=open_task_counts) for task, _ in risky
    ]


@router.get(
    "/tasks/{task_id}",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
    summary="Görev detayı (US-011 / 6.3)",
)
def get_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Görev detayını döner (US-011, sözleşme 6.3).
    Erişim: Görevin ait olduğu projenin üyesi (FR-013).
    - Görev yoksa 404 TASK_NOT_FOUND
    - Proje üyesi değilse 403 PROJECT_ACCESS_DENIED
    """
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise TaskNotFoundException()

    member = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == task.project_id, ProjectMember.user_id == current_user.id)
        .first()
    )
    if not member:
        raise ProjectAccessDeniedException()

    return build_task_response(task)


@router.patch(
    "/tasks/{task_id}",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
    summary="Görevi düzenle (US-013, US-032 / 6.4)",
)
def update_task(
    task_id: int,
    task_in: TaskUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Görev bilgilerini düzenler (US-013, US-032, FR-031, FR-035, FR-036, sözleşme 6.4).
    Erişim: Yönetici (YONETICI rolünde ve projenin üyesi, sözleşme 1.2).
    - Görev yoksa 404 TASK_NOT_FOUND
    - Proje üyesi değilse 403 PROJECT_ACCESS_DENIED
    - Yönetici değilse 403 FORBIDDEN
    - Tarih aralığı hatasında 400 INVALID_DATE_RANGE
    - Etiket bulunamazsa veya bu projeye ait değilse 422 VALIDATION_ERROR
    - Sprint bulunamazsa veya bu projeye ait değilse 422 VALIDATION_ERROR (sprint_id)
    """
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise TaskNotFoundException()

    member = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == task.project_id, ProjectMember.user_id == current_user.id)
        .first()
    )
    if not member:
        raise ProjectAccessDeniedException()

    if current_user.role != SystemRole.YONETICI.value:
        raise ForbiddenException("Bu işlem için yetkiniz yok.")

    update_data = task_in.model_dump(exclude_unset=True)

    if "title" in update_data and (update_data["title"] is None or not str(update_data["title"]).strip()):
        raise CustomAPIException(
            status_code=422,
            code="VALIDATION_ERROR",
            message="Lütfen hatalı alanları düzeltin.",
            fields={"title": "Görev başlığı zorunludur."},
        )

    # Tarih kontrolü (FR-025, FR-031)
    new_start = update_data.get("start_date", task.start_date)
    new_due = update_data.get("due_date", task.due_date)
    if new_start and new_due and new_due < new_start:
        raise InvalidDateRangeException("Teslim tarihi başlangıç tarihinden önce olamaz.")

    # Etiket kontrolü (FR-037)
    if "label_ids" in update_data:
        label_ids = update_data.pop("label_ids")
        if label_ids:
            wanted = set(label_ids)
            labels = db.query(Label).filter(Label.project_id == task.project_id, Label.id.in_(wanted)).all()
            if len(labels) != len(wanted):
                raise CustomAPIException(
                    status_code=422,
                    code="VALIDATION_ERROR",
                    message="Lütfen hatalı alanları düzeltin.",
                    fields={"label_ids": "Etiket bulunamadı veya bu projeye ait değil."},
                )
            task.labels = labels
        else:
            task.labels = []

    # Sprint kontrolü (sözleşme 11.3: sprint aynı projeye ait olmalı)
    if "sprint_id" in update_data:
        validate_sprint_for_project(db, task.project_id, update_data["sprint_id"])

    _preserve_legacy_completion_time(task)
    for field, value in update_data.items():
        setattr(task, field, value)

    task.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)

    return build_task_response(task)


@router.delete(
    "/tasks/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Görevi sil (US-013 / 6.7)",
)
def delete_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Görevi siler (US-013, FR-032, sözleşme 6.7).
    Erişim: Yönetici (YONETICI rolünde ve projenin üyesi, sözleşme 1.2).
    - Görev yoksa 404 TASK_NOT_FOUND
    - Proje üyesi değilse 403 PROJECT_ACCESS_DENIED
    - Yönetici değilse 403 FORBIDDEN
    - Silmede alt görevler cascade kuralı ile otomatik silinir (FR-032).
    """
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise TaskNotFoundException()

    member = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == task.project_id, ProjectMember.user_id == current_user.id)
        .first()
    )
    if not member:
        raise ProjectAccessDeniedException()

    if current_user.role != SystemRole.YONETICI.value:
        raise ForbiddenException("Bu işlem için yetkiniz yok.")

    db.delete(task)
    db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch(
    "/tasks/{task_id}/assignee",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
    summary="Görevi ata (US-012 / 6.6)",
)
def update_task_assignee(
    task_id: int,
    assignee_in: TaskAssigneeUpdateRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    email_service=Depends(get_email_service),
):
    """
    Görevi bir proje üyesine atar veya atamasını kaldırır (US-012, FR-030, sözleşme 6.6).
    Erişim: Yönetici (YONETICI rolünde ve projenin üyesi, sözleşme 1.2).
    - Görev yoksa 404 TASK_NOT_FOUND
    - Proje üyesi değilse 403 PROJECT_ACCESS_DENIED
    - Yönetici değilse 403 FORBIDDEN
    - Atanan kişi projenin üyesi değilse 400 ASSIGNEE_NOT_MEMBER
    - Üyenin kapasitesi tanımsızsa kapasite kontrolü yapılmaz, uyarı verilmez (US-044, FR-074).
    - Kapasitesi tanımlı üyede açık görev puanları + bu görevin puanı kapasiteyi aşıyorsa ve
      `confirm_over_capacity` false ise atama yapılmaz, 409 CAPACITY_EXCEEDED (US-025, FR-073).
      `confirm_over_capacity: true` ile atama yapılır. Görev zaten o kişideyse kontrol yapılmaz.
    """
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise TaskNotFoundException()

    member = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == task.project_id, ProjectMember.user_id == current_user.id)
        .first()
    )
    if not member:
        raise ProjectAccessDeniedException()

    if current_user.role != SystemRole.YONETICI.value:
        raise ForbiddenException("Bu işlem için yetkiniz yok.")

    if assignee_in.assignee_id is not None:
        target_member = (
            db.query(ProjectMember)
            .filter(ProjectMember.project_id == task.project_id, ProjectMember.user_id == assignee_in.assignee_id)
            .first()
        )
        if not target_member:
            raise AssigneeNotMemberException()

    # Kapasite kuralları tek yerde (sözleşme 6.6): kapasitesi tanımsız üyede kontrol
    # yapılmaz, atama engellenmez ve uyarı verilmez (US-044, FR-074).
    if assignee_in.assignee_id != task.assignee_id:
        ensure_assignment_capacity(
            db,
            task.project_id,
            assignee_in.assignee_id,
            assignee_in.confirm_over_capacity,
            task_points=task.story_points or 0,
            exclude_task_id=task.id,
        )

    _preserve_legacy_completion_time(task)
    previous_assignee_id = task.assignee_id
    now = datetime.now(timezone.utc)
    task.assignee_id = assignee_in.assignee_id
    task.updated_at = now

    if (
        assignee_in.assignee_id is not None
        and assignee_in.assignee_id != current_user.id
        and assignee_in.assignee_id != previous_assignee_id
    ):
        add_in_app_notification(
            db,
            Notification(
                user_id=assignee_in.assignee_id,
                type=NotificationType.TASK_ASSIGNED,
                message=f"{current_user.full_name} size '{task.title}' görevini atadı.",
                project_id=task.project_id,
                task_id=task.id,
                is_read=False,
                created_at=now,
            )
        )

    db.commit()
    db.refresh(task)

    if assignee_in.assignee_id is not None and assignee_in.assignee_id != previous_assignee_id:
        queue_task_assignment_email(background_tasks, db, task, current_user, email_service)

    return build_task_response(task)


@router.patch(
    "/tasks/{task_id}/status",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
    summary="Görev durumunu değiştir (US-014 / 6.5)",
)
def update_task_status(
    task_id: int,
    status_in: TaskStatusUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Görev durumunu değiştirir (US-014, FR-033, FR-034, sözleşme 6.5).
    Erişim: görevin atandığı kişi veya Yönetici (YONETICI rolünde ve projenin üyesi, sözleşme 1.2).
    - Yetkisi yoksa 403 NOT_TASK_ASSIGNEE
    - Onay bekleyen veya reddedilen görevde 400 TASK_NOT_ACTIVE
    - position verilirse görev hedef sütunda o sıraya taşınır (#188, FR-043); verilmezse
      sütunun sonuna eklenir. Sütundaki görev sayısından büyük sıra sona yerleştirir.
    """
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise TaskNotFoundException()

    is_assignee = task.assignee_id is not None and task.assignee_id == current_user.id
    is_project_admin = (
        current_user.role == SystemRole.YONETICI.value
        and db.query(ProjectMember)
        .filter(ProjectMember.project_id == task.project_id, ProjectMember.user_id == current_user.id)
        .first()
        is not None
    )
    if not (is_assignee or is_project_admin):
        raise NotTaskAssigneeException()

    if task.status in (TaskStatus.ONAY_BEKLIYOR, TaskStatus.REDDEDILDI):
        raise TaskNotActiveException()

    _preserve_legacy_completion_time(task)
    new_status = TaskStatus(status_in.status.value)
    now = datetime.now(timezone.utc)
    if new_status == TaskStatus.DONE:
        if task.status != TaskStatus.DONE:
            task.completed_at = now
    else:
        task.completed_at = None
    # Durumu ve sütun içindeki sırayı birlikte günceller (#188); position verilmezse sona.
    move_task(db, task, new_status, status_in.position)
    task.updated_at = now
    db.commit()
    db.refresh(task)

    return build_task_response(task)


def _task_for_admin(task_id: int, current_user: User, db: Session) -> Task:
    """Görevi yönetici için getirir: 404 TASK_NOT_FOUND, 403 PROJECT_ACCESS_DENIED / FORBIDDEN."""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise TaskNotFoundException()

    member = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == task.project_id, ProjectMember.user_id == current_user.id)
        .first()
    )
    if not member:
        raise ProjectAccessDeniedException()

    if current_user.role != SystemRole.YONETICI.value:
        raise ForbiddenException("Bu işlem için yetkiniz yok.")

    return task


def _pending_task_for_admin(task_id: int, current_user: User, db: Session) -> Task:
    """Onay bekleyen görevi yönetici için getirir (6.8, 6.9).

    `_task_for_admin` kurallarına ek olarak görev ONAY_BEKLIYOR değilse 400 TASK_NOT_PENDING.
    """
    task = _task_for_admin(task_id, current_user, db)
    if task.status != TaskStatus.ONAY_BEKLIYOR:
        raise TaskNotPendingException()
    return task


def _notify_proposer(
    db: Session,
    task: Task,
    current_user: User,
    notification_type: NotificationType,
    message: str,
    created_at: datetime,
) -> None:
    """Öneriyi yapan kişiye bildirim ekler (FR-051); kendi işlemi için bildirim gitmez."""
    proposer_id = task.created_by_id
    if proposer_id is None or proposer_id == current_user.id:
        return
    add_in_app_notification(
        db,
        Notification(
            user_id=proposer_id,
            type=notification_type,
            message=message,
            project_id=task.project_id,
            task_id=task.id,
            is_read=False,
            created_at=created_at,
        )
    )


@router.post(
    "/tasks/{task_id}/approve",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
    summary="Önerilen görevi onayla (US-031 / 6.8)",
)
def approve_task(
    task_id: int,
    approve_in: TaskApproveRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Onay bekleyen görevi onaylar (US-031, FR-027, FR-028, sözleşme 6.8).
    Erişim: Yönetici (YONETICI rolünde ve projenin üyesi, sözleşme 1.2).
    - Görev yoksa 404 TASK_NOT_FOUND, proje üyesi değilse 403 PROJECT_ACCESS_DENIED
    - Yönetici değilse 403 FORBIDDEN
    - Görev onay beklemiyorsa 400 TASK_NOT_PENDING
    - İstek gövdesi isteğe bağlıdır; verilen title, priority ve story_points göreve işlenir (FR-027).
    - Görev TODO durumuna geçer (FR-028), öneren kişiye TASK_APPROVED bildirimi gider (FR-051).
    """
    task = _pending_task_for_admin(task_id, current_user, db)

    changes = (approve_in or TaskApproveRequest()).model_dump(exclude_unset=True, exclude_none=True)
    for field, value in changes.items():
        setattr(task, field, value)

    now = datetime.now(timezone.utc)
    # Onaylanan görev TODO sütununun sonuna düşer (#188).
    move_task(db, task, TaskStatus.TODO)
    task.updated_at = now
    _notify_proposer(
        db,
        task,
        current_user,
        NotificationType.TASK_APPROVED,
        f"{current_user.full_name} '{task.title}' görevini onayladı.",
        now,
    )
    db.commit()
    db.refresh(task)
    return build_task_response(task)


@router.post(
    "/tasks/{task_id}/reject",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
    summary="Önerilen görevi reddet (US-031 / 6.9)",
)
def reject_task(
    task_id: int,
    reject_in: TaskRejectRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Onay bekleyen görevi reddeder (US-031, FR-027, FR-029, sözleşme 6.9).
    Erişim: Yönetici (YONETICI rolünde ve projenin üyesi, sözleşme 1.2).
    - Görev yoksa 404 TASK_NOT_FOUND, proje üyesi değilse 403 PROJECT_ACCESS_DENIED
    - Yönetici değilse 403 FORBIDDEN
    - Görev onay beklemiyorsa 400 TASK_NOT_PENDING
    - Görev REDDEDILDI durumuna geçer (FR-029), öneren kişiye TASK_REJECTED bildirimi gider;
      `reason` verilmişse bildirim mesajına eklenir.
    """
    task = _pending_task_for_admin(task_id, current_user, db)

    now = datetime.now(timezone.utc)
    move_task(db, task, TaskStatus.REDDEDILDI)
    task.updated_at = now

    reason = (reject_in or TaskRejectRequest()).reason
    message = f"{current_user.full_name} '{task.title}' görevini reddetti."
    if reason:
        message = f"{message} Sebep: {reason}"
    _notify_proposer(db, task, current_user, NotificationType.TASK_REJECTED, message, now)
    db.commit()
    db.refresh(task)
    return build_task_response(task)


@router.post(
    "/tasks/{task_id}/dependencies",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Bağımlılık ekle (US-047 / 6.12)",
)
def create_task_dependency(
    task_id: int,
    dependency_in: TaskDependencyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Görevin başka bir görevin bitmesini beklemesini kaydeder (US-047, FR-040, sözleşme 6.12).
    Erişim: Yönetici (YONETICI rolünde ve projenin üyesi, sözleşme 1.2).
    - Görev veya bağımlılık görevi yoksa 404 TASK_NOT_FOUND
    - Proje üyesi değilse 403 PROJECT_ACCESS_DENIED, yönetici değilse 403 FORBIDDEN
    - Görevler farklı projelerdeyse 400 DIFFERENT_PROJECT
    - Bağımlılık döngü oluşturuyorsa (kendisi dâhil) 400 CIRCULAR_DEPENDENCY
    - Aynı bağımlılık ikinci kez eklenirse liste değişmez, yine 201 döner.
    """
    task = _task_for_admin(task_id, current_user, db)
    task = add_dependency(db, task, dependency_in.depends_on_id)
    return build_task_response(task)


@router.delete(
    "/tasks/{task_id}/dependencies/{depends_on_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Bağımlılığı kaldır (US-047 / 6.12)",
)
def delete_task_dependency(
    task_id: int,
    depends_on_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Görevin bağımlılığını kaldırır (US-047, FR-040, sözleşme 6.12).
    Erişim: Yönetici (YONETICI rolünde ve projenin üyesi, sözleşme 1.2).
    - Görev yoksa 404 TASK_NOT_FOUND
    - Proje üyesi değilse 403 PROJECT_ACCESS_DENIED, yönetici değilse 403 FORBIDDEN
    - Bağımlılık zaten yoksa sonuç aynıdır: 204 döner.
    """
    task = _task_for_admin(task_id, current_user, db)
    remove_dependency(db, task, depends_on_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/tasks/{task_id}/subtasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Alt görev ekle (US-033 / 6.10)",
)
def create_subtask(
    task_id: int,
    task_in: TaskCreateRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    email_service=Depends(get_email_service),
):
    """
    Ana göreve bağlı alt görev oluşturur (US-033, FR-038, FR-039, sözleşme 6.10).
    Alanlar ve kurallar görev oluşturmayla (6.2) aynıdır; proje ve `parent_id` ana görevden alınır.
    Erişim: ana görevin projesinin üyesi.
    - Ana görev yoksa 404 TASK_NOT_FOUND, proje üyesi değilse 403 PROJECT_ACCESS_DENIED
    - Ana görev zaten bir alt görevse 400 NESTED_SUBTASK_NOT_ALLOWED
    - Ekip üyesi eklerse alt görev ONAY_BEKLIYOR durumunda kaydedilir (FR-026)
    """
    parent = db.query(Task).filter(Task.id == task_id).first()
    if not parent:
        raise TaskNotFoundException()

    is_member = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == parent.project_id, ProjectMember.user_id == current_user.id)
        .first()
        is not None
    )
    if not is_member:
        raise ProjectAccessDeniedException()

    subtask = create_task(db, parent.project_id, task_in, current_user, parent=parent)
    queue_task_assignment_email(background_tasks, db, subtask, current_user, email_service)
    return build_task_response(subtask)
