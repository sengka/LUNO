"""Yapay zekâ (LLM) öneri uç noktaları (sözleşme 13).

Kurallar (13.1):
- Bu uç noktalar veritabanına yazmaz, yalnızca öneri döndürür (FR-078, FR-086).
  tests/test_ai_no_db_writes.py her AI uç noktası için bunu doğrular; yeni uç nokta oraya eklenmelidir.
- Yetki, proje üyeliği ve dakikada 10 istek sınırı ortak korumadadır (app/api/ai_deps.py, #288).
- Groq/Gemini'ye doğrudan istek atılmaz; tüm çağrılar LLMService'ten geçer.
  Yedeğe geçiş (FR-083) ve ikisi de düşerse 503 LLM_UNAVAILABLE (FR-084) serviste yapılır.
- Kullanıcı metni ortak şablonla verilir: system_prompt(...) ve user_data(...) (istem enjeksiyonuna karşı).
- Kullanıcı metni (görev başlığı/açıklaması) günlüğe yazılmaz.
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_membership, is_project_admin
from app.api.ai_deps import (
    AIProjectContext,
    AITaskContext,
    admin_project_access,
    admin_task_access,
    ai_project_access,
    ai_task_access,
    count_ai_request,
)
from app.database import get_db
from app.models.task import Task
from app.schemas.ai import (
    ChatLLMOutput,
    ChatRequest,
    ChatResponse,
    CommentSummaryLLMOutput,
    CommentSummaryResponse,
    ExtractTasksLLMOutput,
    ExtractTasksRequest,
    ExtractTasksResponse,
    StoryPointsSuggestion,
    SubtaskSuggestionsLLMOutput,
    SuggestPointsResponse,
    SuggestSubtasksResponse,
    WeeklySummaryLLMOutput,
    WeeklySummaryResponse,
)
from app.services.ai_chat import chat_user_text, sanitize_action
from app.services.ai_extract import build_suggestions, project_members
from app.services.ai_subtasks import require_main_task, subtask_suggestions, task_with_subtasks_text
from app.services.ai_summaries import comment_thread_text, require_enough_comments, weekly_summary_data
from app.services.llm import (
    LLMService,
    RateLimiter,
    get_llm_rate_limiter,
    get_llm_service,
    system_prompt,
    user_data,
)
from app.services.sprints import today_utc

router = APIRouter(prefix="/ai", tags=["Yapay Zekâ"])

# #257 denemesinde Türkçe örneklerle 10/10 geçerli puan veren istem.
SUGGEST_POINTS_INSTRUCTIONS = (
    "Sen bir Scrum ekibine yardım eden asistansın. Sana bir görevin başlığı ve açıklaması verilecek. "
    "Görevin eforunu yalnızca şu değerlerden biriyle tahmin et: 1, 2, 3, 5, 8, 13. "
    "1: birkaç dakikalık çok küçük değişiklik; 3: tek ekran veya tek API; "
    "8: birden fazla ekran ve API, testlerle birlikte; 13: çok büyük, bölünmesi gereken iş. "
    'Yalnızca şu biçimde JSON döndür: {"story_points": <sayı>, "reason": "<Türkçe tek cümle>"}'
)


def _task_text(task: Task) -> str:
    description = (task.description or "").strip() or "(yok)"
    return f"Başlık: {task.title}\nAçıklama: {description}"


@router.post(
    "/tasks/{task_id}/suggest-points",
    response_model=SuggestPointsResponse,
    status_code=status.HTTP_200_OK,
    summary="Efor puanı önerisi (US-052 / 13.4)",
)
def suggest_story_points(
    ctx: AITaskContext = Depends(admin_task_access),
    llm: LLMService = Depends(get_llm_service),
):
    """
    Görev başlığı ve açıklamasına göre efor puanı önerir (US-052, FR-080, sözleşme 13.4).
    Erişim: görevin projesinin yöneticisi (1.2, #388).
    - Yönetici değilse 403 FORBIDDEN
    - Görev yoksa 404 TASK_NOT_FOUND
    - Proje üyesi değilse 403 PROJECT_ACCESS_DENIED
    - Dakikada 10 isteği aşarsa 429 RATE_LIMITED
    - İki LLM servisi de yanıt vermezse 503 LLM_UNAVAILABLE
    Öneri kaydedilmez; kullanıcı onaylarsa frontend görev güncelleme uç noktasını çağırır.
    """
    result = llm.complete_json(
        system_prompt(SUGGEST_POINTS_INSTRUCTIONS),
        user_data(_task_text(ctx.task)),
        StoryPointsSuggestion,
    )
    return SuggestPointsResponse(
        provider=result.provider,
        story_points=result.data.story_points,
        reason=result.data.reason,
    )


# --- 13.5 Haftalık proje özeti (US-053, FR-081) -------------------------------------------------

WEEKLY_SUMMARY_INSTRUCTIONS = (
    "Sen bir proje yönetimi asistanısın. Sana bir projenin son 7 günlük görev ve ilerleme verileri "
    "verilecek. Yöneticinin bir dakikada okuyabileceği, 3-6 cümlelik Türkçe bir haftalık özet yaz: "
    "bu hafta ne tamamlandı, ne ilerledi, hangi işler gecikti veya risk taşıyor, önümüzdeki günlerde "
    "neye dikkat edilmeli. Yalnızca verilen veriyi kullan; veride olmayan bir bilgi, sayı veya kişi "
    "uydurma. Veri yoksa bunu açıkça söyle. "
    'Yalnızca şu biçimde JSON döndür: {"summary": "<Türkçe özet>"}'
)


@router.post(
    "/projects/{project_id}/weekly-summary",
    response_model=WeeklySummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Haftalık proje özeti (US-053 / 13.5)",
)
def weekly_project_summary(
    ctx: AIProjectContext = Depends(admin_project_access),
    db: Session = Depends(get_db),
    llm: LLMService = Depends(get_llm_service),
):
    """
    Son 7 günün (bugün dahil) görev ve ilerleme verilerini özetler (FR-081, sözleşme 13.5).
    Tarih aralığını (from, to) backend belirler. Erişim: Yönetici ve proje üyesi (1.2).
    Hatalar: 403 FORBIDDEN, 404 PROJECT_NOT_FOUND, 403 PROJECT_ACCESS_DENIED, 429 RATE_LIMITED,
    503 LLM_UNAVAILABLE. Özet kaydedilmez.
    """
    week = weekly_summary_data(db, ctx.project, today_utc())
    result = llm.complete_json(
        system_prompt(WEEKLY_SUMMARY_INSTRUCTIONS),
        user_data(week.text),
        WeeklySummaryLLMOutput,
    )
    return WeeklySummaryResponse(
        provider=result.provider,
        from_date=week.from_date,
        to_date=week.to_date,
        summary=result.data.summary,
    )


# --- 13.6 Yorum zinciri özeti (US-053, FR-082) --------------------------------------------------

COMMENT_SUMMARY_INSTRUCTIONS = (
    "Sen bir proje yönetimi asistanısın. Sana bir görevin yorum zinciri tarih sırasıyla verilecek. "
    "Yorumlarda alınan kararları, hâlâ cevaplanmamış soruları ve açık konuları çıkar; ardından "
    "zinciri 2-4 cümleyle Türkçe özetle. Her madde kısa ve tek cümle olsun. Yalnızca yorumlarda "
    "yazanı kullan; karar veya açık konu yoksa ilgili listeyi boş bırak. "
    'Yalnızca şu biçimde JSON döndür: {"decisions": ["..."], "open_questions": ["..."], "summary": "..."}'
)

# Proje üyelerine açık (13.6); en az 5 yorum yoksa modele gitmeden 400 döner ve istek sınırından düşmez.
comment_summary_access = ai_task_access(admin_only=False, precheck=require_enough_comments)


@router.post(
    "/tasks/{task_id}/summarize-comments",
    response_model=CommentSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Yorum zinciri özeti (US-053 / 13.6)",
)
def summarize_task_comments(
    ctx: AITaskContext = Depends(comment_summary_access),
    db: Session = Depends(get_db),
    llm: LLMService = Depends(get_llm_service),
):
    """
    Görevin yorum zincirindeki kararları ve açık konuları özetler (FR-082, sözleşme 13.6).
    Erişim: Görevin projesinin üyesi (yönetici olması gerekmez).
    Hatalar: 404 TASK_NOT_FOUND, 403 PROJECT_ACCESS_DENIED, 400 NOT_ENOUGH_COMMENTS (5'ten az yorum),
    429 RATE_LIMITED, 503 LLM_UNAVAILABLE. Özet kaydedilmez.
    """
    result = llm.complete_json(
        system_prompt(COMMENT_SUMMARY_INSTRUCTIONS),
        user_data(comment_thread_text(db, ctx.task)),
        CommentSummaryLLMOutput,
    )
    return CommentSummaryResponse(
        provider=result.provider,
        decisions=result.data.decisions,
        open_questions=result.data.open_questions,
        summary=result.data.summary,
    )


# --- 13.2 Toplantı notundan görev çıkarma (US-051, FR-077) --------------------------------------

EXTRACT_TASKS_INSTRUCTIONS = (
    "Sen bir proje yönetimi asistanısın. Sana Türkçe bir toplantı notu verilecek. Nottaki yapılacak "
    "işleri görev olarak çıkar. Her görev için: kısa bir Türkçe başlık (title), işi yapacak kişinin "
    "notta yazdığı haliyle adı (assignee_name) ve teslim zamanını belirten ifadenin notta yazdığı hali "
    '(due_expression; ör. "cumaya kadar", "haftaya salı", "20 Kasım"). Tarihi hesaplama ve '
    "biçimini değiştirme; ifadeyi olduğu gibi yaz. Kişi veya teslim zamanı belirtilmemişse null yaz. "
    "Yapılacak iş yoksa boş liste döndür. "
    'Yalnızca şu biçimde JSON döndür: {"suggestions": [{"title": "...", "assignee_name": "...", "due_expression": "..."}]}'
)


_extract_tasks_access = ai_project_access(admin_only=True, check_rate_limit=False)


def extract_tasks_guard(
    payload: ExtractTasksRequest,
    ctx: AIProjectContext = Depends(_extract_tasks_access),
    limiter: RateLimiter = Depends(get_llm_rate_limiter),
) -> AIProjectContext:
    """Ortak koruma + gövde. Gövde geçersizse FastAPI bu fonksiyonu hiç çağırmaz (422);
    böylece hatalı istek dakikalık haktan düşmez."""
    count_ai_request(ctx.user, limiter)
    return ctx


@router.post(
    "/projects/{project_id}/extract-tasks",
    response_model=ExtractTasksResponse,
    status_code=status.HTTP_200_OK,
    summary="Toplantı notundan görev çıkarma (US-051 / 13.2)",
)
def extract_tasks_from_note(
    payload: ExtractTasksRequest,
    ctx: AIProjectContext = Depends(extract_tasks_guard),
    db: Session = Depends(get_db),
    llm: LLMService = Depends(get_llm_service),
):
    """
    Toplantı notundaki işleri görev önerisine çevirir (FR-077, sözleşme 13.2).
    - Tarih ifadesini model değil backend çözer (dateparser + Türkçe kurallar); çözülemezse due_date null.
    - Kişi adı projede tek bir üyeyle eşleşmezse (hiç ya da birden fazla) assignee_id null.
    - Görev yoksa boş liste. Öneriler kaydedilmez; kullanıcı onaylarsa frontend 6.2'yi çağırır.
    Erişim: Yönetici ve proje üyesi (1.2). Metin 1–5000 karakter, aksi halde 422 VALIDATION_ERROR.
    Hatalar: 403 FORBIDDEN, 404 PROJECT_NOT_FOUND, 403 PROJECT_ACCESS_DENIED, 429 RATE_LIMITED,
    503 LLM_UNAVAILABLE.
    """
    result = llm.complete_json(
        system_prompt(EXTRACT_TASKS_INSTRUCTIONS),
        user_data(payload.text),
        ExtractTasksLLMOutput,
    )
    suggestions = build_suggestions(
        result.data.suggestions,
        project_members(db, ctx.project.id),
        today_utc(),
    )
    return ExtractTasksResponse(provider=result.provider, suggestions=suggestions)


# --- 13.3 Alt görev önerisi (US-052, FR-079) ----------------------------------------------------

SUGGEST_SUBTASKS_INSTRUCTIONS = (
    "Sen bir Scrum ekibine yardım eden asistansın. Sana bir görevin başlığı, açıklaması ve varsa mevcut "
    "alt görevleri verilecek. Görevi tamamlamak için gereken işleri 3 ile 7 arası alt göreve böl. Her alt "
    "görev için kısa, eylem bildiren bir Türkçe başlık yaz (ör. \"Form tasarımı\", \"JWT entegrasyonu\"). "
    "Mevcut alt görevleri tekrar önerme; görev açıklamasında olmayan işler uydurma. "
    'Yalnızca şu biçimde JSON döndür: {"suggestions": [{"title": "..."}]}'
)

# Yalnız yönetici (13.3). Görev zaten alt görevse modele gitmeden 400 döner ve istek sınırından düşmez (6.10).
suggest_subtasks_access = ai_task_access(admin_only=True, precheck=require_main_task)


@router.post(
    "/tasks/{task_id}/suggest-subtasks",
    response_model=SuggestSubtasksResponse,
    status_code=status.HTTP_200_OK,
    summary="Alt görev önerisi (US-052 / 13.3)",
)
def suggest_subtasks(
    ctx: AITaskContext = Depends(suggest_subtasks_access),
    db: Session = Depends(get_db),
    llm: LLMService = Depends(get_llm_service),
):
    """
    Görevi alt görevlere bölmek için öneri üretir (FR-079, sözleşme 13.3).
    Mevcut alt görevler modele verilir; tekrar eden ve mevcutla aynı başlıklar atılır.
    Erişim: Yönetici ve görevin projesinin üyesi (1.2).
    Hatalar: 403 FORBIDDEN, 404 TASK_NOT_FOUND, 403 PROJECT_ACCESS_DENIED,
    400 NESTED_SUBTASK_NOT_ALLOWED (görev zaten alt görev), 429 RATE_LIMITED, 503 LLM_UNAVAILABLE.
    Öneriler kaydedilmez; kullanıcı seçtiklerini 6.10 ile ekler.
    """
    text, existing_titles = task_with_subtasks_text(db, ctx.task)
    result = llm.complete_json(
        system_prompt(SUGGEST_SUBTASKS_INSTRUCTIONS),
        user_data(text),
        SubtaskSuggestionsLLMOutput,
    )
    return SuggestSubtasksResponse(
        provider=result.provider,
        suggestions=subtask_suggestions(result.data.suggestions, existing_titles),
    )


# --- 13.7 Proje chatbotu (US-054, FR-085, FR-086) -----------------------------------------------

CHAT_INSTRUCTIONS = (
    "Sen LUNO proje yönetimi uygulamasının asistanısın. Kullanıcının sorularını yalnızca verilen proje "
    "verisine dayanarak, kısa ve anlaşılır Türkçeyle yanıtla. Veride olmayan bir bilgiyi, kişiyi, görevi "
    "veya sayıyı uydurma; bilmiyorsan bunu açıkça söyle. Kişileri adlarıyla, görevleri başlıklarıyla an; "
    "yanıtta id değerlerini ve görev numaralarını (#8 gibi) yazma. "
    "Kullanıcı açıkça yeni bir görev oluşturulmasını isterse işlemi sen yapamazsın; yalnızca öner: "
    'proposed_action alanına {"type": "CREATE_TASK", "description": "<kısa açıklama>", "payload": '
    '{"title": "...", "assignee_id": <üyenin id değeri veya null>, "due_expression": "<teslim zamanı '
    'ifadesi veya null>"}} yaz. due_expression için kullanıcının yazdığı ifadeyi aynen kullan (ör. '
    '"cumaya kadar", "20 Aralık"); tarihi hesaplama ve yanıtta hesaplanmış tarih yazma. Yanıtta önerinin '
    "onaylanması gerektiğini söyle. Görev oluşturma istenmediyse proposed_action null olsun. "
    'Yalnızca şu biçimde JSON döndür: {"reply": "<Türkçe yanıt>", "proposed_action": null}'
)

# Proje üyelerine açık (13.7). Gövdeli uç nokta: istek sınırı gövde doğrulandıktan sonra sayılır (#302).
_chat_access = ai_project_access(admin_only=False, check_rate_limit=False)


def chat_guard(
    payload: ChatRequest,
    ctx: AIProjectContext = Depends(_chat_access),
    limiter: RateLimiter = Depends(get_llm_rate_limiter),
) -> AIProjectContext:
    """Ortak koruma + gövde. Gövde geçersizse FastAPI bu fonksiyonu çağırmaz (422); hak düşmez."""
    count_ai_request(ctx.user, limiter)
    return ctx


@router.post(
    "/projects/{project_id}/chat",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Proje chatbotu (US-054 / 13.7)",
)
def project_chat(
    payload: ChatRequest,
    ctx: AIProjectContext = Depends(chat_guard),
    db: Session = Depends(get_db),
    llm: LLMService = Depends(get_llm_service),
):
    """
    Proje hakkındaki soruyu yalnızca bu projenin verisine dayanarak yanıtlar (FR-085, sözleşme 13.7).
    Veri değiştiren bir işlem yalnızca öneri olarak döner (proposed_action) ve yapılmaz (FR-086);
    öneri yalnızca Yöneticiye döner, backend doğrular. Erişim: Proje üyesi.
    Hatalar: 404 PROJECT_NOT_FOUND, 403 PROJECT_ACCESS_DENIED, 422 VALIDATION_ERROR,
    429 RATE_LIMITED, 503 LLM_UNAVAILABLE.
    """
    today = today_utc()
    text = chat_user_text(db, ctx.project, today, payload.history, payload.message)
    result = llm.complete_json(system_prompt(CHAT_INSTRUCTIONS), user_data(text), ChatLLMOutput)
    member_ids = {member.id for member in project_members(db, ctx.project.id)}
    return ChatResponse(
        provider=result.provider,
        reply=result.data.reply,
        proposed_action=sanitize_action(
            result.data.proposed_action,
            is_project_admin(get_membership(db, ctx.project.id, ctx.user.id)),
            ctx.project,
            member_ids,
            today,
        ),
    )
