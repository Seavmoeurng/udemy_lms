import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


class CertificateSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    verification_code: str
    student_name: str
    course_title: str
    pdf_url: str
    issued_at: datetime


class CertificateVerificationResponse(BaseModel):
    valid: bool
    verification_code: str
    student_name: str
    course_title: str
    pdf_url: str
    download_url: str
    issued_at: datetime


class EnrollmentCourseItem(BaseModel):
    enrollment_id: uuid.UUID
    course_id: uuid.UUID
    course_title: str
    course_slug: str
    thumbnail_url: str | None = None
    level: str | None = None
    progress_pct: float
    enrolled_at: datetime
    completed_at: datetime | None = None
    certificate_code: str | None = None
    certificate_pdf_url: str | None = None


class QuizQuestionPublic(BaseModel):
    id: str
    question: str
    options: list[str]


QuizText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class QuizQuestionWithAnswer(BaseModel):
    id: QuizText
    question: QuizText
    options: list[QuizText] = Field(min_length=2, max_length=10)
    correct_index: int = Field(ge=0)

    @model_validator(mode="after")
    def _correct_option_exists(self) -> "QuizQuestionWithAnswer":
        if self.correct_index >= len(self.options):
            raise ValueError("correct_index must point to one of the options")
        return self


class QuizPublicResponse(BaseModel):
    id: uuid.UUID
    lecture_id: uuid.UUID
    passing_score: int
    questions: list[QuizQuestionPublic]


class QuizUpsertRequest(BaseModel):
    questions_payload: list[QuizQuestionWithAnswer] = Field(min_length=1, max_length=100)
    passing_score: int = Field(default=70, ge=1, le=100)

    @model_validator(mode="after")
    def _unique_question_ids(self) -> "QuizUpsertRequest":
        ids = [q.id for q in self.questions_payload]
        if len(set(ids)) != len(ids):
            raise ValueError("question ids must be unique")
        return self


class QuizEditorResponse(BaseModel):
    """Includes the correct answers: only for the course's instructor or an admin."""

    lecture_id: uuid.UUID
    passing_score: int
    questions: list[dict[str, Any]]


class LearnLectureItem(BaseModel):
    id: uuid.UUID
    section_id: uuid.UUID
    title: str
    content_type: str
    article_content: str | None = None
    media_id: uuid.UUID | None = None
    stream_url: str | None = None
    duration_sec: int
    is_free_preview: bool
    sort_order: int
    watched_seconds: int = 0
    is_completed: bool = False
    last_watched_at: datetime | None = None
    quiz: QuizPublicResponse | None = None


class LearnSectionItem(BaseModel):
    id: uuid.UUID
    title: str
    sort_order: int
    lectures: list[LearnLectureItem] = Field(default_factory=list)


class CourseLearnResponse(BaseModel):
    enrollment_id: uuid.UUID
    course_id: uuid.UUID
    course_title: str
    course_slug: str
    progress_pct: float
    enrolled_at: datetime
    completed_at: datetime | None = None
    certificate: CertificateSummary | None = None
    sections: list[LearnSectionItem] = Field(default_factory=list)


class ProgressUpdateRequest(BaseModel):
    watched_seconds: int = Field(default=0, ge=0)
    is_completed: bool = False


class ProgressUpdateResponse(BaseModel):
    enrollment_id: uuid.UUID
    lecture_id: uuid.UUID
    watched_seconds: int
    is_completed: bool
    progress_pct: float
    completed_at: datetime | None = None
    certificate: CertificateSummary | None = None


class QuizSubmitRequest(BaseModel):
    answers: dict[str, int]


class QuizSubmitResponse(BaseModel):
    lecture_id: uuid.UUID
    score: int
    passing_score: int
    passed: bool
    correct_count: int
    total_questions: int
    lecture_completed: bool
    progress_pct: float
    certificate: CertificateSummary | None = None


class ReviewUpsertRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=4000)


class ReviewItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    user_name: str
    course_id: uuid.UUID
    rating: int
    comment: str
    created_at: datetime


class PaginatedReviewsResponse(BaseModel):
    course_id: uuid.UUID
    avg_rating: float
    total_reviews: int
    histogram: dict[str, int]
    page: int
    limit: int
    items: list[ReviewItem]


class QACreateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    parent_id: uuid.UUID | None = None


class QAThreadNode(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lecture_id: uuid.UUID
    user_id: uuid.UUID
    user_name: str
    parent_id: uuid.UUID | None = None
    body: str
    created_at: datetime
    replies: list["QAThreadNode"] = Field(default_factory=list)
