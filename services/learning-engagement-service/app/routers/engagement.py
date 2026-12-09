import uuid

from fastapi import APIRouter, Depends, Query, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import CurrentUser, get_current_user
from app.core.clients import fetch_user
from app.core.events import learning_rabbit
from app.core.exceptions import ProblemException
from app.core.minio_client import presign_certificate_download
from app.db.session import get_db
from app.models.learning import Certificate, Enrollment, QAThread, Review
from app.schemas.learning import (
    CertificateVerificationResponse,
    PaginatedReviewsResponse,
    QACreateRequest,
    QAThreadNode,
    ReviewItem,
    ReviewUpsertRequest,
)

router = APIRouter(prefix="/api/v1", tags=["Reviews, Q&A & Certificates"])


@router.post("/courses/{course_id}/reviews", response_model=ReviewItem)
async def upsert_course_review(
    course_id: uuid.UUID,
    payload: ReviewUpsertRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReviewItem:
    enrolled = (
        await db.execute(
            select(Enrollment.id).where(
                Enrollment.user_id == current_user.id,
                Enrollment.course_id == course_id,
            )
        )
    ).scalar_one_or_none()
    if enrolled is None:
        raise ProblemException(
            status_code=status.HTTP_403_FORBIDDEN,
            title="Forbidden",
            detail="You must be enrolled in this course to submit a review.",
        )

    review = (
        await db.execute(
            select(Review).where(
                Review.user_id == current_user.id,
                Review.course_id == course_id,
            )
        )
    ).scalar_one_or_none()

    if review is None:
        review = Review(
            user_id=current_user.id,
            course_id=course_id,
            rating=payload.rating,
            comment=payload.comment.strip(),
        )
    else:
        review.rating = payload.rating
        review.comment = payload.comment.strip()

    db.add(review)
    await db.commit()
    await db.refresh(review)

    avg_val = await db.scalar(
        select(func.coalesce(func.avg(Review.rating), 0.0)).where(
            Review.course_id == course_id
        )
    )
    avg_rating = round(float(avg_val or 0.0), 2)
    await learning_rabbit.publish_review_submitted(
        course_id=str(course_id),
        avg_rating=avg_rating,
    )

    user_info = await fetch_user(current_user.id)
    return ReviewItem(
        id=review.id,
        user_id=review.user_id,
        user_name=str(user_info.get("full_name") or "Student"),
        course_id=review.course_id,
        rating=review.rating,
        comment=review.comment,
        created_at=review.created_at,
    )


@router.get("/courses/{course_id}/reviews", response_model=PaginatedReviewsResponse)
async def list_course_reviews(
    course_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
) -> PaginatedReviewsResponse:
    all_reviews = list(
        (
            await db.execute(
                select(Review)
                .where(Review.course_id == course_id)
                .order_by(Review.created_at.desc())
            )
        )
        .scalars()
        .all()
    )

    total_reviews = len(all_reviews)
    histogram = {"1": 0, "2": 0, "3": 0, "4": 0, "5": 0}
    rating_sum = 0
    for rev in all_reviews:
        rating_sum += rev.rating
        key = str(rev.rating)
        if key in histogram:
            histogram[key] += 1

    avg_rating = round(rating_sum / total_reviews, 2) if total_reviews > 0 else 0.0

    start = (page - 1) * limit
    paged = all_reviews[start : start + limit]
    items: list[ReviewItem] = []
    for rev in paged:
        user_info = await fetch_user(rev.user_id)
        items.append(
            ReviewItem(
                id=rev.id,
                user_id=rev.user_id,
                user_name=str(user_info.get("full_name") or "Student"),
                course_id=rev.course_id,
                rating=rev.rating,
                comment=rev.comment,
                created_at=rev.created_at,
            )
        )

    return PaginatedReviewsResponse(
        course_id=course_id,
        avg_rating=avg_rating,
        total_reviews=total_reviews,
        histogram=histogram,
        page=page,
        limit=limit,
        items=items,
    )


@router.get("/lectures/{lecture_id}/qa", response_model=list[QAThreadNode])
async def list_lecture_qa(
    lecture_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> list[QAThreadNode]:
    rows = list(
        (
            await db.execute(
                select(QAThread)
                .where(QAThread.lecture_id == lecture_id)
                .order_by(QAThread.created_at.asc())
            )
        )
        .scalars()
        .all()
    )

    nodes: dict[uuid.UUID, QAThreadNode] = {}
    for row in rows:
        nodes[row.id] = QAThreadNode(
            id=row.id,
            lecture_id=row.lecture_id,
            user_id=row.user_id,
            user_name=row.user_name,
            parent_id=row.parent_id,
            body=row.body,
            created_at=row.created_at,
            replies=[],
        )

    roots: list[QAThreadNode] = []
    for row in rows:
        node = nodes[row.id]
        if row.parent_id and row.parent_id in nodes:
            nodes[row.parent_id].replies.append(node)
        else:
            roots.append(node)

    return roots


@router.post(
    "/lectures/{lecture_id}/qa",
    response_model=QAThreadNode,
    status_code=status.HTTP_201_CREATED,
)
async def create_lecture_qa(
    lecture_id: uuid.UUID,
    payload: QACreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> QAThreadNode:
    if payload.parent_id is not None:
        parent = (
            await db.execute(
                select(QAThread).where(
                    QAThread.id == payload.parent_id,
                    QAThread.lecture_id == lecture_id,
                )
            )
        ).scalar_one_or_none()
        if parent is None:
            raise ProblemException(
                status_code=status.HTTP_404_NOT_FOUND,
                title="Not Found",
                detail=f"Parent Q&A thread {payload.parent_id} was not found on this lecture.",
            )

    user_info = await fetch_user(current_user.id)
    user_name = str(user_info.get("full_name") or "User")

    entry = QAThread(
        lecture_id=lecture_id,
        user_id=current_user.id,
        user_name=user_name,
        parent_id=payload.parent_id,
        body=payload.body.strip(),
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)

    return QAThreadNode(
        id=entry.id,
        lecture_id=entry.lecture_id,
        user_id=entry.user_id,
        user_name=entry.user_name,
        parent_id=entry.parent_id,
        body=entry.body,
        created_at=entry.created_at,
        replies=[],
    )


@router.get(
    "/certificates/{verification_code}",
    response_model=CertificateVerificationResponse,
)
async def verify_certificate(
    verification_code: str,
    db: AsyncSession = Depends(get_db),
) -> CertificateVerificationResponse:
    cert = (
        await db.execute(
            select(Certificate).where(
                Certificate.verification_code == verification_code.strip()
            )
        )
    ).scalar_one_or_none()
    if cert is None:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"Certificate '{verification_code}' was not found.",
        )

    download_url = await run_in_threadpool(
        presign_certificate_download,
        cert.verification_code,
    )

    return CertificateVerificationResponse(
        valid=True,
        verification_code=cert.verification_code,
        student_name=cert.student_name,
        course_title=cert.course_title,
        pdf_url=cert.pdf_url,
        download_url=download_url,
        issued_at=cert.issued_at,
    )
