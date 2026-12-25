import re
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.auth import CurrentUser, require_instructor
from app.core.exceptions import ProblemException
from app.core.identity_client import get_instructor_info
from app.core.redis_client import invalidate_catalog_cache
from app.db.session import get_db
from app.models.catalog import Category, Course, CourseStatus, Lecture, Section
from app.schemas.catalog import (
    CategorySummary,
    CourseCreateRequest,
    CourseDetailResponse,
    CourseListItem,
    CourseUpdateRequest,
    InstructorInfo,
    LectureCreateRequest,
    LectureResponse,
    SectionActionRequest,
    SectionResponse,
)

router = APIRouter(prefix="/api/v1/instructor", tags=["Instructor Studio"])


def _slugify(title: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "course"
    return f"{base[:220]}-{uuid.uuid4().hex[:6]}"


async def _get_owned_course(
    db: AsyncSession,
    course_id: uuid.UUID,
    instructor_id: uuid.UUID,
    *,
    load_curriculum: bool = False,
) -> Course:
    stmt = select(Course).where(Course.id == course_id).execution_options(populate_existing=True)
    if load_curriculum:
        stmt = stmt.options(
            selectinload(Course.category),
            selectinload(Course.sections).selectinload(Section.lectures),
        )
    else:
        stmt = stmt.options(selectinload(Course.category))

    course = (await db.execute(stmt)).scalar_one_or_none()
    if course is None:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"Course {course_id} was not found.",
        )
    if course.instructor_id != instructor_id:
        raise ProblemException(
            status_code=status.HTTP_403_FORBIDDEN,
            title="Forbidden",
            detail="You do not own this course.",
        )
    return course


async def _to_course_detail(course: Course) -> CourseDetailResponse:
    inst = InstructorInfo.model_validate(await get_instructor_info(course.instructor_id))
    sections_out: list[SectionResponse] = []
    total_lectures = 0
    total_duration_sec = 0
    for sec in sorted(course.sections, key=lambda s: s.sort_order):
        lectures_out = [
            LectureResponse.model_validate(lec)
            for lec in sorted(sec.lectures, key=lambda l: l.sort_order)
        ]
        total_lectures += len(lectures_out)
        total_duration_sec += sum(l.duration_sec for l in lectures_out)
        sections_out.append(
            SectionResponse(
                id=sec.id,
                course_id=sec.course_id,
                title=sec.title,
                sort_order=sec.sort_order,
                lectures=lectures_out,
            )
        )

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
        total_lectures=total_lectures,
        total_duration_sec=total_duration_sec,
        created_at=course.created_at,
        sections=sections_out,
    )


@router.get("/courses", response_model=list[CourseListItem])
async def list_instructor_courses(
    current_user: CurrentUser = Depends(require_instructor),
    db: AsyncSession = Depends(get_db),
) -> list[CourseListItem]:
    stmt = (
        select(Course)
        .options(selectinload(Course.category))
        .where(Course.instructor_id == current_user.id)
        .order_by(Course.created_at.desc())
    )
    courses = list((await db.execute(stmt)).scalars().all())
    inst = await get_instructor_info(current_user.id)
    return [
        CourseListItem(
            id=c.id,
            instructor_id=c.instructor_id,
            instructor_name=inst.get("full_name"),
            category_id=c.category_id,
            category=CategorySummary.model_validate(c.category) if c.category else None,
            title=c.title,
            slug=c.slug,
            subtitle=c.subtitle,
            language=c.language,
            price=c.price,
            level=c.level,
            status=c.status,
            thumbnail_url=c.thumbnail_url,
            avg_rating=c.avg_rating,
            total_students=c.total_students,
            created_at=c.created_at,
        )
        for c in courses
    ]


@router.post("/courses", response_model=CourseDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_draft_course(
    payload: CourseCreateRequest,
    current_user: CurrentUser = Depends(require_instructor),
    db: AsyncSession = Depends(get_db),
) -> CourseDetailResponse:
    cat = (
        await db.execute(select(Category).where(Category.id == payload.category_id))
    ).scalar_one_or_none()
    if cat is None:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"Category {payload.category_id} was not found.",
        )

    course = Course(
        instructor_id=current_user.id,
        category_id=payload.category_id,
        title=payload.title.strip(),
        slug=_slugify(payload.title),
        subtitle=payload.subtitle.strip(),
        description=payload.description,
        language=payload.language.strip(),
        price=payload.price,
        level=payload.level,
        status=CourseStatus.DRAFT,
        thumbnail_url=payload.thumbnail_url,
    )
    db.add(course)
    await db.commit()

    loaded = await _get_owned_course(db, course.id, current_user.id, load_curriculum=True)
    return await _to_course_detail(loaded)


@router.get("/courses/{course_id}", response_model=CourseDetailResponse)
async def get_instructor_course(
    course_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_instructor),
    db: AsyncSession = Depends(get_db),
) -> CourseDetailResponse:
    loaded = await _get_owned_course(db, course_id, current_user.id, load_curriculum=True)
    return await _to_course_detail(loaded)


@router.patch("/courses/{course_id}", response_model=CourseDetailResponse)
async def update_course(
    course_id: uuid.UUID,
    payload: CourseUpdateRequest,
    current_user: CurrentUser = Depends(require_instructor),
    db: AsyncSession = Depends(get_db),
) -> CourseDetailResponse:
    course = await _get_owned_course(db, course_id, current_user.id, load_curriculum=True)
    updates = payload.model_dump(exclude_unset=True)

    if "category_id" in updates and updates["category_id"] is not None:
        cat = (
            await db.execute(select(Category).where(Category.id == updates["category_id"]))
        ).scalar_one_or_none()
        if cat is None:
            raise ProblemException(
                status_code=status.HTTP_404_NOT_FOUND,
                title="Not Found",
                detail=f"Category {updates['category_id']} was not found.",
            )
        course.category_id = updates["category_id"]

    for field in ("title", "subtitle", "description", "language", "price", "level", "thumbnail_url"):
        if field in updates and updates[field] is not None:
            val = updates[field].strip() if isinstance(updates[field], str) and field != "description" else updates[field]
            setattr(course, field, val)
        elif field == "thumbnail_url" and field in updates:
            course.thumbnail_url = None

    db.add(course)
    await db.commit()
    if course.status == CourseStatus.PUB:
        await invalidate_catalog_cache()

    loaded = await _get_owned_course(db, course.id, current_user.id, load_curriculum=True)
    return await _to_course_detail(loaded)


@router.post("/courses/{course_id}/submit", response_model=CourseDetailResponse)
async def submit_course_for_review(
    course_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_instructor),
    db: AsyncSession = Depends(get_db),
) -> CourseDetailResponse:
    course = await _get_owned_course(db, course_id, current_user.id, load_curriculum=True)
    if course.status != CourseStatus.DRAFT:
        raise ProblemException(
            status_code=status.HTTP_409_CONFLICT,
            title="Conflict",
            detail=f"Only DRAFT courses can be submitted for review (current status: {course.status.value}).",
        )

    total_sections = len(course.sections)
    total_lectures = sum(len(sec.lectures) for sec in course.sections)
    if total_sections < 1 or total_lectures < 1:
        raise ProblemException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            title="Unprocessable Entity",
            detail="Course must contain at least 1 section and 1 lecture before submission.",
        )

    course.status = CourseStatus.REV
    course.review_feedback = None
    db.add(course)
    await db.commit()

    loaded = await _get_owned_course(db, course.id, current_user.id, load_curriculum=True)
    return await _to_course_detail(loaded)


@router.post("/courses/{course_id}/sections", response_model=list[SectionResponse])
async def create_or_reorder_sections(
    course_id: uuid.UUID,
    payload: SectionActionRequest,
    current_user: CurrentUser = Depends(require_instructor),
    db: AsyncSession = Depends(get_db),
) -> list[SectionResponse]:
    course = await _get_owned_course(db, course_id, current_user.id, load_curriculum=True)

    if payload.reorder:
        section_map = {sec.id: sec for sec in course.sections}
        for item in payload.reorder:
            sec = section_map.get(item.id)
            if sec is None:
                raise ProblemException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    title="Not Found",
                    detail=f"Section {item.id} does not belong to course {course_id}.",
                )
            sec.sort_order = item.sort_order
            db.add(sec)
        await db.commit()
    elif payload.title:
        next_order = payload.sort_order
        if next_order is None:
            max_order = await db.scalar(
                select(func.coalesce(func.max(Section.sort_order), 0)).where(
                    Section.course_id == course.id
                )
            )
            next_order = int(max_order or 0) + 1
        new_sec = Section(
            course_id=course.id,
            title=payload.title.strip(),
            sort_order=next_order,
        )
        db.add(new_sec)
        await db.commit()

    if course.status == CourseStatus.PUB:
        await invalidate_catalog_cache()

    refreshed = await _get_owned_course(db, course.id, current_user.id, load_curriculum=True)
    return [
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
        for sec in sorted(refreshed.sections, key=lambda s: s.sort_order)
    ]


@router.post(
    "/sections/{section_id}/lectures",
    response_model=LectureResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_lecture(
    section_id: uuid.UUID,
    payload: LectureCreateRequest,
    current_user: CurrentUser = Depends(require_instructor),
    db: AsyncSession = Depends(get_db),
) -> LectureResponse:
    stmt = (
        select(Section)
        .options(selectinload(Section.course))
        .where(Section.id == section_id)
    )
    section = (await db.execute(stmt)).scalar_one_or_none()
    if section is None:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"Section {section_id} was not found.",
        )
    if section.course.instructor_id != current_user.id:
        raise ProblemException(
            status_code=status.HTTP_403_FORBIDDEN,
            title="Forbidden",
            detail="You do not own the course containing this section.",
        )

    # Otherwise an instructor could gain access to another's video by re-using its media_id.
    if payload.media_id is not None:
        used_by_other = await db.scalar(
            select(Lecture.id)
            .join(Section, Lecture.section_id == Section.id)
            .join(Course, Section.course_id == Course.id)
            .where(
                Lecture.media_id == payload.media_id,
                Course.instructor_id != current_user.id,
            )
            .limit(1)
        )
        if used_by_other is not None:
            raise ProblemException(
                status_code=status.HTTP_403_FORBIDDEN,
                title="Forbidden",
                detail="This video belongs to another instructor.",
            )

    sort_order = payload.sort_order
    if sort_order is None:
        max_order = await db.scalar(
            select(func.coalesce(func.max(Lecture.sort_order), 0)).where(
                Lecture.section_id == section.id
            )
        )
        sort_order = int(max_order or 0) + 1

    lecture = Lecture(
        section_id=section.id,
        title=payload.title.strip(),
        content_type=payload.content_type,
        article_content=payload.article_content,
        media_id=payload.media_id,
        video_hls_url=payload.video_hls_url,
        duration_sec=payload.duration_sec,
        is_free_preview=payload.is_free_preview,
        sort_order=sort_order,
    )
    db.add(lecture)
    await db.commit()
    await db.refresh(lecture)

    if section.course.status == CourseStatus.PUB:
        await invalidate_catalog_cache()

    return LectureResponse.model_validate(lecture)
