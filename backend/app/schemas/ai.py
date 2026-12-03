"""Yapay zekâ (LLM) öneri şemaları (sözleşme 13)."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import STORY_POINT_VALUES

LLMProviderName = Literal["groq", "gemini"]


class StoryPointsSuggestion(BaseModel):
    """Modelden beklenen JSON (13.4). LLMService yanıtı bu şemayla doğrular.

    Model 1, 2, 3, 5, 8, 13 dışında bir puan döndürürse doğrulama başarısız olur ve
    servis yedek modele geçer; ikisi de uymazsa 503 LLM_UNAVAILABLE döner. Böylece
    uç nokta sözleşme dışı bir puanı hiçbir zaman döndürmez.
    """

    story_points: int
    reason: str = Field(..., min_length=1)

    @field_validator("story_points")
    @classmethod
    def must_be_story_point(cls, value: int) -> int:
        if value not in STORY_POINT_VALUES:
            raise ValueError("Efor puanı 1, 2, 3, 5, 8 veya 13 olmalıdır.")
        return value

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Gerekçe boş olamaz.")
        return value


class SuggestPointsResponse(StoryPointsSuggestion):
    """POST /ai/tasks/{task_id}/suggest-points yanıtı (13.4)."""

    provider: LLMProviderName


def _clean_items(items: list[str]) -> list[str]:
    return [item.strip() for item in items if item and item.strip()]


class WeeklySummaryLLMOutput(BaseModel):
    """Haftalık özet için modelden beklenen JSON (13.5)."""

    summary: str = Field(..., min_length=1)

    @field_validator("summary")
    @classmethod
    def strip_summary(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Özet boş olamaz.")
        return value


class WeeklySummaryResponse(BaseModel):
    """POST /ai/projects/{project_id}/weekly-summary yanıtı (13.5)."""

    model_config = ConfigDict(populate_by_name=True)

    provider: LLMProviderName
    from_date: date = Field(..., alias="from")
    to_date: date = Field(..., alias="to")
    summary: str


class CommentSummaryLLMOutput(WeeklySummaryLLMOutput):
    """Yorum zinciri özeti için modelden beklenen JSON (13.6). Listeler boş olabilir."""

    decisions: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)

    @field_validator("decisions", "open_questions")
    @classmethod
    def clean_items(cls, value: list[str]) -> list[str]:
        return _clean_items(value)


class CommentSummaryResponse(BaseModel):
    """POST /ai/tasks/{task_id}/summarize-comments yanıtı (13.6)."""

    provider: LLMProviderName
    decisions: list[str]
    open_questions: list[str]
    summary: str


# --- 13.2 Toplantı notundan görev çıkarma (US-051, #302) -------------------------------------

MEETING_NOTE_MAX_CHARS = 5000
TASK_TITLE_MAX_CHARS = 200  # görev başlığı sınırı (6.2); öneri doğrudan görev olarak kaydedilebilsin


class ExtractTasksRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=MEETING_NOTE_MAX_CHARS, description="Toplantı notu (en fazla 5000 karakter)")

    @field_validator("text")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Toplantı notu boş olamaz.")
        return value


class ExtractedTaskLLM(BaseModel):
    """Modelin her görev için döndürdüğü alanlar. Tarihi model hesaplamaz, ifadeyi aynen verir."""

    title: str = ""
    assignee_name: str | None = None
    due_expression: str | None = None

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        return value.strip()[:TASK_TITLE_MAX_CHARS]

    @field_validator("assignee_name", "due_expression")
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None


class ExtractTasksLLMOutput(BaseModel):
    """Modelden beklenen JSON (13.2). Başlığı boş öneriler atılır; görev yoksa liste boştur."""

    suggestions: list[ExtractedTaskLLM]

    @field_validator("suggestions")
    @classmethod
    def drop_untitled(cls, value: list[ExtractedTaskLLM]) -> list[ExtractedTaskLLM]:
        return [item for item in value if item.title]


class TaskSuggestion(BaseModel):
    title: str
    assignee_id: int | None
    assignee_name: str | None
    due_date: date | None


class ExtractTasksResponse(BaseModel):
    """POST /ai/projects/{project_id}/extract-tasks yanıtı (13.2)."""

    provider: LLMProviderName
    suggestions: list[TaskSuggestion]


# --- 13.3 Alt görev önerisi (US-052, #303) -----------------------------------------------------

class SubtaskTitleLLM(BaseModel):
    title: str = ""

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        return value.strip()[:TASK_TITLE_MAX_CHARS]


class SubtaskSuggestionsLLMOutput(BaseModel):
    """Modelden beklenen JSON (13.3). Başlığı boş öneriler atılır."""

    suggestions: list[SubtaskTitleLLM]

    @field_validator("suggestions")
    @classmethod
    def drop_untitled(cls, value: list[SubtaskTitleLLM]) -> list[SubtaskTitleLLM]:
        return [item for item in value if item.title]


class SubtaskSuggestion(BaseModel):
    title: str


class SuggestSubtasksResponse(BaseModel):
    """POST /ai/tasks/{task_id}/suggest-subtasks yanıtı (13.3)."""

    provider: LLMProviderName
    suggestions: list[SubtaskSuggestion]


# --- 13.7 Proje chatbotu (US-054, #369) --------------------------------------------------------

CHAT_MESSAGE_MAX_CHARS = 1000
CHAT_HISTORY_MAX_ITEMS = 50
CHAT_HISTORY_ITEM_MAX_CHARS = 4000
CHAT_HISTORY_USED = 10  # modele verilen son mesaj sayısı


class ChatHistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=CHAT_HISTORY_ITEM_MAX_CHARS)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=CHAT_MESSAGE_MAX_CHARS)
    history: list[ChatHistoryItem] = Field(default_factory=list, max_length=CHAT_HISTORY_MAX_ITEMS)

    @field_validator("message")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Mesaj boş olamaz.")
        return value.strip()


class ProposedActionLLM(BaseModel):
    """Modelin önerdiği işlem. Backend doğrulamadan kullanıcıya gitmez (ai_chat.sanitize_action)."""

    type: str = ""
    description: str = ""
    payload: dict = Field(default_factory=dict)


class ChatLLMOutput(BaseModel):
    reply: str = Field(..., min_length=1)
    proposed_action: ProposedActionLLM | None = None

    @field_validator("reply")
    @classmethod
    def strip_reply(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Yanıt boş olamaz.")
        return value


class ProposedAction(BaseModel):
    type: Literal["CREATE_TASK"]
    description: str
    endpoint: str
    payload: dict


class ChatResponse(BaseModel):
    """POST /ai/projects/{project_id}/chat yanıtı (13.7)."""

    provider: LLMProviderName
    reply: str
    proposed_action: ProposedAction | None
