import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.auth import CurrentUser, require_admin
from app.core.exceptions import ProblemException
from app.core.identity_client import get_instructor_info
from app.core.redis_client import invalidate_catalog_cache
from app.db.session import get_db
from app.models.catalog import Course, CourseStatus, Section
from app.schemas.catalog import (
    CategorySummary,
    CourseDetailResponse,
    CourseReviewRequest,
    InstructorInfo,
    LectureResponse,
    PendingCourseItem,
    SectionResponse,
)

router = APIRouter(prefix="/api/v1/admin/courses", tags=["Admin Moderation"])


@router.get("/pending", response_model=list[PendingCourseItem])
async def list_pending_courses(
    _: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[PendingCourseItem]:
    stmt = (
        select(Course)
        .options(
            selectinload(Course.category),
            selectinload(Course.sections).selectinload(Section.lectures),
        )
        .where(Course.status == CourseStatus.REV)
        .order_by(Course.created_at.asc())
    )
    courses = list((await db.execute(stmt)).scalars().all())
    items: list[PendingCourseItem] = []
    for course in courses:
        inst = InstructorInfo.model_validate(await get_instructor_info(course.instructor_id))
        items.append(
            PendingCourseItem(
                id=course.id,
                instructor_id=course.instructor_id,
                instructor=inst,
                category=CategorySummary.model_validate(course.category),
                title=course.title,
                slug=course.slug,
                subtitle=course.subtitle,
                price=course.price,
                level=course.level,
                status=course.status,
                thumbnail_url=course.thumbnail_url,
                total_sections=len(course.sections),
                total_lectures=sum(len(s.lectures) for s in course.sections),
                created_at=course.created_at,
            )
        )
    return items


@router.patch("/{course_id}/review", response_model=CourseDetailResponse)
async def review_course(
    course_id: uuid.UUID,
    payload: CourseReviewRequest,
    _: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> CourseDetailResponse:
    stmt = (
        select(Course)
        .options(
            selectinload(Course.category),
            selectinload(Course.sections).selectinload(Section.lectures),
        )
        .where(Course.id == course_id)
    )
    course = (await db.execute(stmt)).scalar_one_or_none()
    if course is None:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"Course {course_id} was not found.",
        )

    if course.status != CourseStatus.REV:
        raise ProblemException(
            status_code=status.HTTP_409_CONFLICT,
            title="Conflict",
            detail=f"Only courses in REV status can be reviewed (current status: {course.status.value}).",
        )

    course.status = CourseStatus.PUB if payload.action == "APPROVE" else CourseStatus.DRAFT
    course.review_feedback = payload.feedback
    db.add(course)
    await db.commit()
    await db.refresh(course)

    await invalidate_catalog_cache()

    inst = InstructorInfo.model_validate(await get_instructor_info(course.instructor_id))
    sections_out = [
        SectionResponse(
            id=sec.id,
            course_id=sec.course_id,
            title=sec.title,
            sort_order=sec.sort_order,
            lectures=[
                LectureResponse.model_validate(l)
                for l in sorted(sec.lectures, key=lambda lec: lec.sort_order)
            ],
        )
        for sec in sorted(course.sections, key=lambda s: s.sort_order)
    ]

    return CourseDetailResponse(
        id=course.id,
        instructor_id=course.instructor_id,
        instructor=inst,
        category_id=course.category_id,
        category=CategorySummary.model_validate(course.category),
        title=course.title,
        slug=course.slug,
        subtitle=course.subtitle,
        description=course.description,
        language=course.language,
        price=course.price,
        level=course.level,
        status=course.status,
        thumbnail_url=course.thumbnail_url,
        review_feedback=course.review_feedback,
        avg_rating=course.avg_rating,
        total_students=course.total_students,
        total_lectures=sum(len(s.lectures) for s in sections_out),
        total_duration_sec=sum(l.duration_sec for s in sections_out for l in s.lectures),
        created_at=course.created_at,
        sections=sections_out,
    )
