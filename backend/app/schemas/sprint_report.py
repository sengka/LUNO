"""Sprint raporu (Word) istek ve yanıt şemaları (sözleşme 11.4 – 11.5)."""

import enum
from datetime import date

from pydantic import BaseModel, Field, field_validator, model_validator


class MeetingType(str, enum.Enum):
    SPRINT_PLANNING = "SPRINT_PLANNING"
    SPRINT_REVIEW = "SPRINT_REVIEW"
    RETROSPECTIVE = "RETROSPECTIVE"


MEETING_LABELS = {
    MeetingType.SPRINT_PLANNING: "Sprint toplantısı",
    MeetingType.SPRINT_REVIEW: "Sprint review",
    MeetingType.RETROSPECTIVE: "Retrospektif",
}

MEETING_NOTES_MAX = 500
LIVE_ENV_NOTE_MAX = 1000


class SprintReportMeeting(BaseModel):
    type: MeetingType
    date: date
    participant_ids: list[int] = Field(..., min_length=1)
    notes: str = Field(default="", max_length=MEETING_NOTES_MAX)

    @field_validator("participant_ids")
    @classmethod
    def unique_participants(cls, v: list[int]) -> list[int]:
        return list(dict.fromkeys(v))

    @field_validator("notes")
    @classmethod
    def strip_notes(cls, v: str) -> str:
        return v.strip()


class SprintReportRequest(BaseModel):
    """Raporu oluşturma isteği (11.5). Bilgiler kaydedilmez; yalnızca bu rapor için kullanılır."""

    meetings: list[SprintReportMeeting] = Field(..., min_length=3, max_length=3)
    live_env_note: str = Field(default="", max_length=LIVE_ENV_NOTE_MAX)

    @field_validator("live_env_note")
    @classmethod
    def strip_note(cls, v: str) -> str:
        return v.strip()

    @model_validator(mode="after")
    def one_meeting_per_type(self):
        if {m.type for m in self.meetings} != set(MeetingType):
            raise ValueError(
                "Her toplantı tipinden (SPRINT_PLANNING, SPRINT_REVIEW, RETROSPECTIVE) bir tane olmalıdır."
            )
        return self


class SprintReportPreparedBy(BaseModel):
    full_name: str
    project_role: str


class SprintReportMember(BaseModel):
    id: int
    full_name: str


class SprintReportDefaultsResponse(BaseModel):
    """Rapor bilgileri penceresinin hazır değerleri (11.4)."""

    prepared_by: SprintReportPreparedBy
    members: list[SprintReportMember]
    meetings: list[SprintReportMeeting]
    live_env_note: str = ""


class SprintReportRisk(BaseModel):
    risk: str = ""
    impact: str = ""
    mitigation: str = ""


class SprintReportRetro(BaseModel):
    went_well: list[str] = Field(default_factory=list)
    to_improve: list[str] = Field(default_factory=list)
    actions: list[str] = Field(default_factory=list)


class SprintReportNextOrder(BaseModel):
    start: str = ""
    middle: str = ""
    end: str = ""


class SprintReportLLMOutput(BaseModel):
    """Modelin yazdığı yorum metinleri. Tablolar ve sayılar koddan gelir."""

    summary: str = ""
    open_reasons: str = ""
    live_env: str = ""
    retro: SprintReportRetro = Field(default_factory=SprintReportRetro)
    risks: list[SprintReportRisk] = Field(default_factory=list)
    next_order: SprintReportNextOrder = Field(default_factory=SprintReportNextOrder)
    demo: str = ""
