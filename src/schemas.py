import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator, field_validator


class HiringRequest(BaseModel):
    role: str = Field(min_length=1, description="Target job title")
    location: str = Field(min_length=1, description="Hiring market")
    seniority: str = ""
    work_mode: str = ""
    currency: str = ""


class ClarityCheck(BaseModel):
    is_clear: bool
    questions: list[str] = Field(max_length=3, description="Only unresolved gaps")

    @model_validator(mode="after")
    def consistent(self):
        if self.is_clear == bool(self.questions) or any(
            not q.strip() for q in self.questions
        ):
            raise ValueError("Ask 1–3 questions only for unclear requests")
        return self


class SearchPlan(BaseModel):
    title_variants: list[str] = Field(min_length=2, max_length=4)
    location: str = Field(min_length=1)
    country_code: str = Field(pattern="^[a-z]{2}$")
    max_days_old: int = Field(default=30, ge=1, le=90)
    target_n: int = Field(default=150, ge=1, le=500)
    single_page: bool = False
    assumption: str = ""
    change_summary: str = ""


class ListingFacts(BaseModel):
    relevant: bool
    skills: list[str] = Field(description="Explicitly mentioned concrete skills")
    seniority: Literal["intern", "junior", "mid", "senior", "lead", "unknown"]


class PostingAnalysis(ListingFacts):
    id: str


class IndexedBatch(BaseModel):
    model_config = {"extra": "forbid"}

    @property
    def items(self):
        return [
            PostingAnalysis(id=str(i), **getattr(self, key).model_dump())
            for i, key in enumerate(type(self).model_fields, 1)
        ]


def indexed_schema(size):
    from pydantic import create_model

    return create_model(
        "BatchAnalysis",
        __base__=IndexedBatch,
        **{f"listing_{i}": (ListingFacts, ...) for i in range(1, size + 1)},
    )


class BatchAnalysis(BaseModel):
    items: list[PostingAnalysis]


Confidence = Literal["High", "Medium", "Low"]


class Insight(BaseModel):
    topic: Literal["Demand", "Pay", "Skills", "Employers"]
    statement: str
    confidence: Confidence
    postings_count: int


class Recommendations(BaseModel):
    title: str
    salary_band: str
    skills: list[str]


class HiringOutlook(BaseModel):
    rating: Literal["Favourable", "Competitive", "Hard to fill"]
    reason: str
    confidence: Confidence

    @field_validator("reason")
    @classmethod
    def one_line(cls, value):
        if not value.strip() or len(value.splitlines()) != 1 or len(value) > 200:
            raise ValueError("One concise outlook reason required")
        return value


class RunNotes(BaseModel):
    clarifications: list[dict[str, str]]
    postings_analysed: int
    notes: list[str]


class ReportFields(BaseModel):
    summary: str
    insights: list[Insight] = Field(min_length=4, max_length=6)
    recommendations: Recommendations
    run_notes: RunNotes

    @field_validator("summary")
    @classmethod
    def short_summary(cls, text):
        if (
            len(text.splitlines()) != 1
            or len(re.findall(r"[.!?]+(?=\s|$)", text)) not in (2, 3)
            or not text.endswith((".", "!", "?"))
        ):
            raise ValueError("Summary must contain two or three sentences")
        return text


class Brief(ReportFields):
    outlook: HiringOutlook


class NoEvidence(ReportFields):
    status: Literal["insufficient_data"] = "insufficient_data"
    outlook: None = None


class BriefPlan(BaseModel):
    """Only editorial ordering is delegated. Metric values remain typed Python facts."""

    lead: Literal["Demand", "Pay", "Skills", "Employers"]
