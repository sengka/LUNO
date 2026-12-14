"""Proje chatbotu için yardımcılar (US-054, FR-085, FR-086, sözleşme 13.7, #369).

- build_project_context: Modele yalnızca bu projenin verisini verir (FR-085).
- chat_user_text: Proje verisi, sohbet geçmişi ve soruyu uzunluk sınırına sığacak biçimde birleştirir.
  Soru her zaman korunur; geçmişe sınırlı bir alan ayrılır, kalan alan proje verisine verilir.
- sanitize_action: Modelin önerdiği işlemi doğrular. Geçersizse None döner; işlem hiçbir zaman
  burada yapılmaz (FR-086).

Yalnızca okur; veritabanına yazmaz (13.1).
"""

from datetime import date
from typing import Optional

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.config import settings
from app.models.enums import RISK_LEVEL_ORDER, ProjectRole, TaskStatus
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.sprint import Sprint
from app.models.task import Task
from app.models.user import User
from app.schemas.ai import CHAT_HISTORY_USED, ChatHistoryItem, ProposedAction, ProposedActionLLM
from app.schemas.task import TaskCreateRequest
from app.services.ai_summaries import STATUS_LABELS
from app.services.turkish_dates import resolve_due_date
from app.services.risk import calculate_risk_level, load_open_task_counts

HISTORY_BUDGET = 3000  # geçmişe ayrılan en fazla karakter
HISTORY_ITEM_MAX = 600  # geçmişteki tek mesajın modele giden en fazla uzunluğu
TASK_LIMIT = 80  # modele gönderilen en fazla görev
OPEN_STATUSES = {TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.REVIEW_TESTING}

# Modelin önerdiği görevden yalnızca bu alanlar alınır (6.2'nin istek gövdesinin bir kısmı).
# Tarihleri model hesaplamaz (gerçek denemede "cumaya kadar" → yanlış gün, #369): modelin yazdığı
# due_date / start_date yok sayılır; teslim tarihi due_expression'dan backend'de çözülür (#302).
ALLOWED_PAYLOAD_FIELDS = ("title", "description", "assignee_id", "priority", "story_points")


# --- Proje verisi -----------------------------------------------------------------------------

def _member_rows(db: Session, project_id: int) -> list[tuple[User, ProjectMember]]:
    return (
        db.query(User, ProjectMember)
        .join(ProjectMember, ProjectMember.user_id == User.id)
        .filter(ProjectMember.project_id == project_id)
        .order_by(User.full_name)
        .all()
    )


def _task_sort_key(task: Task, risk_rank: int) -> tuple:
    # Önce açık görevler (yüksek risk ve yakın teslim önce), sonra diğerleri.
    is_open = TaskStatus(task.status) in OPEN_STATUSES
    due = task.due_date or date.max
    return (not is_open, -risk_rank, due, task.id)


def build_project_context(db: Session, project: Project, today: date, max_chars: int) -> str:
    members = _member_rows(db, project.id)
    lines = [
        f"Bugün: {today.isoformat()}",
        f"Proje: {project.name} (id {project.id})",
        f"Proje tarihleri: {project.start_date} – {project.end_date}",
    ]
    if getattr(project, "description", None):
        lines.append(f"Proje açıklaması: {project.description}")

    lines.append(f"Üyeler ({len(members)}):")
    for user, membership in members:
        role = "Yönetici" if membership.project_role == ProjectRole.YONETICI.value else "Ekip Üyesi"
        technical = f", teknik rol: {membership.technical_role}" if membership.technical_role else ""
        lines.append(f"- {user.full_name} (id {user.id}, {role}{technical})")

    sprint = (
        db.query(Sprint)
        .filter(Sprint.project_id == project.id, Sprint.start_date <= today, Sprint.end_date >= today)
        .order_by(Sprint.start_date.desc())
        .first()
    )
    if sprint:
        goal = f", hedef: {sprint.goal}" if sprint.goal else ""
        lines.append(f"Aktif sprint: {sprint.name} ({sprint.start_date} – {sprint.end_date}{goal})")
    else:
        lines.append("Aktif sprint: yok")

    tasks = db.query(Task).filter(Task.project_id == project.id).all()
    counts = load_open_task_counts(db, tasks)
    ranked = []
    for task in tasks:
        risk = calculate_risk_level(task, today=today, open_task_counts=counts)
        rank = RISK_LEVEL_ORDER.index(risk) + 1 if risk else 0
        ranked.append((task, risk, rank))
    ranked.sort(key=lambda item: _task_sort_key(item[0], item[2]))

    lines.append(f"Görevler (toplam {len(tasks)}; önce açık ve riskli olanlar):")
    header = "\n".join(lines)
    used = len(header)
    task_lines = []
    for task, risk, _ in ranked[:TASK_LIMIT]:
        parts = [f"- [#{task.id}] {task.title}", f"durum: {STATUS_LABELS[TaskStatus(task.status)]}"]
        parts.append(f"sorumlu: {task.assignee.full_name}" if task.assignee else "sorumlu: atanmamış")
        if task.due_date:
            parts.append(f"teslim: {task.due_date}")
            if TaskStatus(task.status) in OPEN_STATUSES and task.due_date < today:
                parts.append("GECİKMİŞ")
        if task.priority:
            parts.append(f"öncelik: {task.priority.value if hasattr(task.priority, 'value') else task.priority}")
        if task.story_points:
            parts.append(f"puan: {task.story_points}")
        if risk:
            parts.append(f"risk: {risk.value}")
        if task.parent_id:
            parts.append(f"alt görev (#{task.parent_id})")
        line = " · ".join(parts)
        if used + len(line) + 1 > max_chars:
            break
        task_lines.append(line)
        used += len(line) + 1

    omitted = len(tasks) - len(task_lines)
    if omitted:
        task_lines.append(f"(Uzunluk sınırı nedeniyle {omitted} görev gösterilmedi.)")
    if not tasks:
        task_lines.append("(Projede görev yok.)")
    return "\n".join([header] + task_lines)


# --- Modele giden metin -----------------------------------------------------------------------

def _history_text(history: list[ChatHistoryItem]) -> str:
    """Son 10 mesajı, en yeniden geriye doğru, HISTORY_BUDGET'a sığdığı kadar alır."""
    kept: list[str] = []
    used = 0
    for item in reversed(history[-CHAT_HISTORY_USED:]):
        content = item.content.strip()
        if len(content) > HISTORY_ITEM_MAX:
            content = content[:HISTORY_ITEM_MAX] + "…"
        speaker = "Kullanıcı" if item.role == "user" else "Asistan"
        line = f"{speaker}: {content}"
        if used + len(line) + 1 > HISTORY_BUDGET:
            break
        kept.append(line)
        used += len(line) + 1
    kept.reverse()
    return "\n".join(kept) if kept else "(yok)"


def chat_user_text(db: Session, project: Project, today: date, history: list[ChatHistoryItem], message: str) -> str:
    history_part = f"### Önceki konuşma\n{_history_text(history)}"
    question_part = f"### Kullanıcının sorusu\n{message}"
    # user_data() en fazla LLM_MAX_INPUT_CHARS alır; soru ve geçmişten kalan alan proje verisine.
    context_budget = settings.LLM_MAX_INPUT_CHARS - len(history_part) - len(question_part) - 100
    context = build_project_context(db, project, today, max_chars=max(context_budget, 500))
    return f"### Proje verisi\n{context}\n\n{history_part}\n\n{question_part}"


# --- Önerilen işlemin doğrulanması (FR-086) ---------------------------------------------------

def sanitize_action(
    action: Optional[ProposedActionLLM], is_admin: bool, project: Project, member_ids: set[int], today: date
) -> Optional[ProposedAction]:
    """Modelin önerisini doğrular; uymayan öneri atılır (None). İşlem burada yapılmaz.

    Teslim tarihi: modelin verdiği ifade (due_expression, ör. "cumaya kadar") Türkçe tarih
    çözücüyle tarihe çevrilir. Çözülemezse due_date eklenmez; arayüz tarihi kullanıcıya seçtirir.
    """
    if action is None:
        return None
    if not is_admin:
        return None  # Ekip Üyesi ana görev oluşturamaz (6.2); öneri yalnızca proje yöneticisine (#388)
    if action.type.strip().upper() != "CREATE_TASK":
        return None

    fields = {k: v for k, v in action.payload.items() if k in ALLOWED_PAYLOAD_FIELDS and v not in (None, "")}
    expression = action.payload.get("due_expression")
    due = resolve_due_date(expression, today) if isinstance(expression, str) else None
    if due is not None:
        fields["due_date"] = due
    try:
        payload = TaskCreateRequest(**fields)
    except (ValidationError, TypeError):
        return None
    if payload.assignee_id is not None and payload.assignee_id not in member_ids:
        return None

    clean = payload.model_dump(mode="json", include={*ALLOWED_PAYLOAD_FIELDS, "due_date"}, exclude_none=True)
    description = action.description.strip() or f"'{payload.title}' görevini oluştur"
    return ProposedAction(
        type="CREATE_TASK",
        description=description[:300],
        endpoint=f"POST /projects/{project.id}/tasks",
        payload=clean,
    )
