import hashlib
import math
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import Select, asc, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ProblemException
from app.core.identity_client import get_instructor_info
from app.core.redis_client import (
    CATEGORIES_CACHE_KEY,
    CATEGORIES_TTL_SECONDS,
    COURSE_DETAIL_TTL_SECONDS,
    COURSE_LIST_TTL_SECONDS,
    get_json,
    set_json,
)
from app.db.session import get_db
from app.models.catalog import Category, Course, CourseLevel, CourseStatus, Lecture, Section
from app.schemas.catalog import (
    CategoryNode,
    CategorySummary,
    CourseDetailResponse,
    CourseListItem,
    InstructorInfo,
    InternalCourseResponse,
    InternalLectureOwnerResponse,
    InternalMediaAccessResponse,
    LectureResponse,
    PaginatedCoursesResponse,
    SectionResponse,
)

router = APIRouter(prefix="/api/v1", tags=["Public Catalog"])


def _build_category_tree(categories: list[Category]) -> list[CategoryNode]:
    nodes: dict[uuid.UUID, CategoryNode] = {}
    for cat in categories:
        nodes[cat.id] = CategoryNode(
            id=cat.id,
            name=cat.name,
            slug=cat.slug,
            parent_id=cat.parent_id,
            children=[],
        )

    roots: list[CategoryNode] = []
    for cat in categories:
        node = nodes[cat.id]
        if cat.parent_id and cat.parent_id in nodes:
            nodes[cat.parent_id].children.append(node)
        else:
            roots.append(node)
    return roots


@router.get("/categories", response_model=list[CategoryNode])
async def list_categories(db: AsyncSession = Depends(get_db)) -> list[CategoryNode]:
    cached = await get_json(CATEGORIES_CACHE_KEY)
    if isinstance(cached, list):
        return [CategoryNode.model_validate(item) for item in cached]

    result = await db.execute(select(Category).order_by(Category.name.asc()))
    categories = list(result.scalars().all())
    tree = _build_category_tree(categories)
    await set_json(
        CATEGORIES_CACHE_KEY,
        [node.model_dump(mode="json") for node in tree],
        CATEGORIES_TTL_SECONDS,
    )
    return tree


@router.get("/courses", response_model=PaginatedCoursesResponse)
async def search_courses(
    q: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=140),
    level: CourseLevel | None = Query(default=None),
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    max_price: Decimal | None = Query(default=None, ge=Decimal("0.00")),
    sort: str = Query(
        default="popular",
        pattern="^(popular|rating|newest|price_asc|price_desc)$",
    ),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedCoursesResponse:
    cache_raw = f"{q}|{category}|{level.value if level else ''}|{min_rating}|{max_price}|{sort}|{page}|{limit}"
    cache_key = "catalog:courses:" + hashlib.sha256(cache_raw.encode("utf-8")).hexdigest()[:24]
    cached = await get_json(cache_key)
    if isinstance(cached, dict):
        return PaginatedCoursesResponse.model_validate(cached)

    stmt: Select[tuple[Course]] = (
        select(Course)
        .options(selectinload(Course.category))
        .where(Course.status == CourseStatus.PUB)
    )

    if q and q.strip():
        term = q.strip()
        pattern = f"%{term}%"
        search_doc = func.to_tsvector(
            "english",
            func.coalesce(Course.title, "")
            + " "
            + func.coalesce(Course.subtitle, "")
            + " "
            + func.coalesce(Course.description, ""),
        )
        ts_query = func.plainto_tsquery("english", term)
        stmt = stmt.where(
            or_(
                search_doc.op("@@")(ts_query),
                Course.title.ilike(pattern),
                Course.subtitle.ilike(pattern),
                Course.description.ilike(pattern),
            )
        )

    if category and category.strip():
        cat_res = await db.execute(
            select(Category).where(Category.slug == category.strip().lower())
        )
        matched_cat = cat_res.scalar_one_or_none()
        if matched_cat is None:
            return PaginatedCoursesResponse(
                items=[], total=0, page=page, limit=limit, total_pages=0
            )
        child_res = await db.execute(
            select(Category.id).where(Category.parent_id == matched_cat.id)
        )
        cat_ids = [matched_cat.id, *list(child_res.scalars().all())]
        stmt = stmt.where(Course.category_id.in_(cat_ids))

    if level is not None:
        stmt = stmt.where(Course.level == level)

    if min_rating is not None:
        stmt = stmt.where(Course.avg_rating >= min_rating)

    if max_price is not None:
        stmt = stmt.where(Course.price <= max_price)

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = int((await db.scalar(count_stmt)) or 0)

    sort_clauses = {
        "popular": (desc(Course.total_students), desc(Course.avg_rating), desc(Course.created_at)),
        "rating": (desc(Course.avg_rating), desc(Course.total_students), desc(Course.created_at)),
        "newest": (desc(Course.created_at),),
        "price_asc": (asc(Course.price), desc(Course.created_at)),
        "price_desc": (desc(Course.price), desc(Course.created_at)),
    }
    stmt = stmt.order_by(*sort_clauses[sort]).offset((page - 1) * limit).limit(limit)

    courses = list((await db.execute(stmt)).scalars().all())
    items: list[CourseListItem] = []
    for course in courses:
        inst = await get_instructor_info(course.instructor_id)
        items.append(
            CourseListItem(
                id=course.id,
                instructor_id=course.instructor_id,
                instructor_name=inst.get("full_name"),
                category_id=course.category_id,
                category=CategorySummary.model_validate(course.category) if course.category else None,
                title=course.title,
                slug=course.slug,
                subtitle=course.subtitle,
                language=course.language,
                price=course.price,
                level=course.level,
                status=course.status,
                thumbnail_url=course.thumbnail_url,
                avg_rating=course.avg_rating,
                total_students=course.total_students,
                created_at=course.created_at,
            )
        )

    total_pages = math.ceil(total / limit) if total > 0 else 0
    response = PaginatedCoursesResponse(
        items=items,
        total=total,
        page=page,
        limit=limit,
        total_pages=total_pages,
    )
    await set_json(cache_key, response.model_dump(mode="json"), COURSE_LIST_TTL_SECONDS)
    return response


@router.get("/courses/{slug}", response_model=CourseDetailResponse)
async def get_course_by_slug(
    slug: str,
    db: AsyncSession = Depends(get_db),
) -> CourseDetailResponse:
    cache_key = f"catalog:course:slug:{slug}"
    cached = await get_json(cache_key)
    if isinstance(cached, dict):
        return CourseDetailResponse.model_validate(cached)

    stmt = (
        select(Course)
        .options(
            selectinload(Course.category),
            selectinload(Course.sections).selectinload(Section.lectures),
        )
        .where(Course.slug == slug, Course.status == CourseStatus.PUB)
    )
    course = (await db.execute(stmt)).scalar_one_or_none()
    if course is None:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"Published course '{slug}' was not found.",
        )

    instructor_data = await get_instructor_info(course.instructor_id)
    instructor = InstructorInfo.model_validate(instructor_data)

    sections_out: list[SectionResponse] = []
    total_lectures = 0
    total_duration_sec = 0

    for sec in sorted(course.sections, key=lambda s: s.sort_order):
        lectures_out: list[LectureResponse] = []
        for lec in sorted(sec.lectures, key=lambda l: l.sort_order):
            total_lectures += 1
            total_duration_sec += lec.duration_sec
            lectures_out.append(
                LectureResponse(
                    id=lec.id,
                    section_id=lec.section_id,
                    title=lec.title,
                    content_type=lec.content_type,
                    article_content=lec.article_content if lec.is_free_preview else None,
                    # A media_id is enough to request a stream URL, so never expose paid ones.
                    media_id=lec.media_id if lec.is_free_preview else None,
                    video_hls_url=lec.video_hls_url if lec.is_free_preview else None,
                    duration_sec=lec.duration_sec,
                    is_free_preview=lec.is_free_preview,
                    sort_order=lec.sort_order,
                )
            )
        sections_out.append(
            SectionResponse(
                id=sec.id,
                course_id=sec.course_id,
                title=sec.title,
                sort_order=sec.sort_order,
                lectures=lectures_out,
            )
        )

    detail = CourseDetailResponse(
        id=course.id,
        instructor_id=course.instructor_id,
        instructor=instructor,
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
    await set_json(cache_key, detail.model_dump(mode="json"), COURSE_DETAIL_TTL_SECONDS)
    return detail


@router.get("/internal/lectures/{lecture_id}/owner", response_model=InternalLectureOwnerResponse)
async def get_internal_lecture_owner(
    lecture_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> InternalLectureOwnerResponse:
    stmt = (
        select(Course.id, Course.instructor_id)
        .join(Section, Section.course_id == Course.id)
        .join(Lecture, Lecture.section_id == Section.id)
        .where(Lecture.id == lecture_id)
    )
    row = (await db.execute(stmt)).one_or_none()
    if row is None:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"Lecture {lecture_id} was not found.",
        )
    return InternalLectureOwnerResponse(
        lecture_id=lecture_id, course_id=row.id, instructor_id=row.instructor_id
    )


@router.get("/internal/media/{media_id}/access", response_model=InternalMediaAccessResponse)
async def get_internal_media_access(
    media_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> InternalMediaAccessResponse:
    """Who may stream a media asset: everyone (published free preview) or its instructors."""
    stmt = (
        select(Course.instructor_id, Course.status, Lecture.is_free_preview)
        .join(Section, Section.course_id == Course.id)
        .join(Lecture, Lecture.section_id == Section.id)
        .where(Lecture.media_id == media_id)
    )
    rows = (await db.execute(stmt)).all()
    if not rows:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"No lecture uses media {media_id}.",
        )
    return InternalMediaAccessResponse(
        media_id=media_id,
        is_public=any(r.is_free_preview and r.status == CourseStatus.PUB for r in rows),
        instructor_ids=list({r.instructor_id for r in rows}),
    )


@router.get("/internal/courses/{course_id}", response_model=InternalCourseResponse)
async def get_internal_course(
    course_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> InternalCourseResponse:
    stmt = (
        select(Course)
        .options(selectinload(Course.sections).selectinload(Section.lectures))
        .where(Course.id == course_id)
    )
    course = (await db.execute(stmt)).scalar_one_or_none()
    if course is None:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"Course {course_id} was not found.",
        )

    sections_out = [
        SectionResponse(
            id=sec.id,
            course_id=sec.course_id,
            title=sec.title,
            sort_order=sec.sort_order,
            lectures=[
                LectureResponse.model_validate(lec)
                for lec in sorted(sec.lectures, key=lambda l: l.sort_order)
            ],
        )
        for sec in sorted(course.sections, key=lambda s: s.sort_order)
    ]

    return InternalCourseResponse(
        id=course.id,
        instructor_id=course.instructor_id,
        category_id=course.category_id,
        title=course.title,
        slug=course.slug,
        subtitle=course.subtitle,
        language=course.language,
        price=course.price,
        level=course.level,
        status=course.status,
        thumbnail_url=course.thumbnail_url,
        avg_rating=course.avg_rating,
        total_students=course.total_students,
        sections=sections_out,
    )
