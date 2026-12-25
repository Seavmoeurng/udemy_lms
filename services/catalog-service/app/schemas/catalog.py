import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, model_validator

from app.models.catalog import CourseLevel, CourseStatus, LectureContentType

PriceFloat = Annotated[
    Decimal,
    PlainSerializer(lambda v: float(v), return_type=float, when_used="json"),
]


class CategoryNode(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    parent_id: uuid.UUID | None = None
    children: list["CategoryNode"] = Field(default_factory=list)


class CategorySummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    parent_id: uuid.UUID | None = None


class InstructorInfo(BaseModel):
    id: uuid.UUID
    full_name: str
    headline: str | None = None
    avatar_url: str | None = None
    role: str = "INSTRUCTOR"


class LectureResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    section_id: uuid.UUID
    title: str
    content_type: LectureContentType
    article_content: str | None = None
    media_id: uuid.UUID | None = None
    video_hls_url: str | None = None
    duration_sec: int
    is_free_preview: bool
    sort_order: int


class SectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    title: str
    sort_order: int
    lectures: list[LectureResponse] = Field(default_factory=list)


class CourseListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    instructor_id: uuid.UUID
    instructor_name: str | None = None
    category_id: uuid.UUID
    category: CategorySummary | None = None
    title: str
    slug: str
    subtitle: str
    language: str
    price: PriceFloat
    level: CourseLevel
    status: CourseStatus
    thumbnail_url: str | None = None
    avg_rating: float
    total_students: int
    created_at: datetime


class PaginatedCoursesResponse(BaseModel):
    items: list[CourseListItem]
    total: int
    page: int
    limit: int
    total_pages: int


class CourseDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    instructor_id: uuid.UUID
    instructor: InstructorInfo
    category_id: uuid.UUID
    category: CategorySummary
    title: str
    slug: str
    subtitle: str
    description: str
    language: str
    price: PriceFloat
    level: CourseLevel
    status: CourseStatus
    thumbnail_url: str | None = None
    review_feedback: str | None = None
    avg_rating: float
    total_students: int
    total_lectures: int
    total_duration_sec: int
    created_at: datetime
    sections: list[SectionResponse] = Field(default_factory=list)


class InternalCourseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    instructor_id: uuid.UUID
    category_id: uuid.UUID
    title: str
    slug: str
    subtitle: str
    language: str
    price: PriceFloat
    level: CourseLevel
    status: CourseStatus
    thumbnail_url: str | None = None
    avg_rating: float
    total_students: int
    sections: list[SectionResponse] = Field(default_factory=list)


class InternalLectureOwnerResponse(BaseModel):
    lecture_id: uuid.UUID
    course_id: uuid.UUID
    instructor_id: uuid.UUID


class InternalMediaAccessResponse(BaseModel):
    media_id: uuid.UUID
    is_public: bool
    instructor_ids: list[uuid.UUID]


class CourseCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    category_id: uuid.UUID
    subtitle: str = Field(default="", max_length=500)
    description: str = Field(default="", max_length=20000)
    language: str = Field(default="English", min_length=2, max_length=64)
    price: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"), le=Decimal("99999.99"))
    level: CourseLevel = CourseLevel.BEG
    thumbnail_url: str | None = Field(default=None, max_length=512)


class CourseUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=255)
    category_id: uuid.UUID | None = None
    subtitle: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=20000)
    language: str | None = Field(default=None, min_length=2, max_length=64)
    price: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("99999.99"))
    level: CourseLevel | None = None
    thumbnail_url: str | None = Field(default=None, max_length=512)


class SectionOrderItem(BaseModel):
    id: uuid.UUID
    sort_order: int = Field(ge=0)


class SectionActionRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    sort_order: int | None = Field(default=None, ge=0)
    reorder: list[SectionOrderItem] | None = None

    @model_validator(mode="after")
    def validate_create_or_reorder(self) -> "SectionActionRequest":
        if not self.title and not self.reorder:
            raise ValueError("Provide either 'title' to create a section or 'reorder' to reorder sections.")
        return self


class LectureCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    content_type: LectureContentType = LectureContentType.VID
    article_content: str | None = None
    media_id: uuid.UUID | None = None
    video_hls_url: str | None = Field(default=None, max_length=1024)
    duration_sec: int = Field(default=0, ge=0)
    is_free_preview: bool = False
    sort_order: int | None = Field(default=None, ge=0)


class CourseReviewRequest(BaseModel):
    action: Literal["APPROVE", "REJECT"]
    feedback: str | None = Field(default=None, max_length=2000)


class PendingCourseItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    instructor_id: uuid.UUID
    instructor: InstructorInfo
    category: CategorySummary
    title: str
    slug: str
    subtitle: str
    price: PriceFloat
    level: CourseLevel
    status: CourseStatus
    thumbnail_url: str | None = None
    total_sections: int
    total_lectures: int
    created_at: datetime
