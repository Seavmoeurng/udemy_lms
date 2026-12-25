import asyncio
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.auth import CurrentUser, get_current_user, require_instructor_or_admin
from app.core.clients import fetch_course, fetch_lecture_instructor_id
from app.core.exceptions import ProblemException
from app.core.media_client import fetch_signed_stream_url
from app.core.progress_service import extract_lecture_ids, update_lecture_progress_and_certificate
from app.db.session import get_db
from app.models.learning import Enrollment, LectureProgress, Quiz
from app.schemas.learning import (
    CertificateSummary,
    CourseLearnResponse,
    EnrollmentCourseItem,
    LearnLectureItem,
    LearnSectionItem,
    ProgressUpdateRequest,
    ProgressUpdateResponse,
    QuizEditorResponse,
    QuizPublicResponse,
    QuizQuestionPublic,
    QuizSubmitRequest,
    QuizSubmitResponse,
    QuizUpsertRequest,
)

router = APIRouter(prefix="/api/v1", tags=["Learning & Progress"])


@router.get("/enrollments/me", response_model=list[EnrollmentCourseItem])
async def get_my_enrollments(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EnrollmentCourseItem]:
    stmt = (
        select(Enrollment)
        .options(selectinload(Enrollment.certificate))
        .where(Enrollment.user_id == current_user.id)
        .order_by(Enrollment.enrolled_at.desc())
    )
    enrollments = list((await db.execute(stmt)).scalars().all())
    items: list[EnrollmentCourseItem] = []

    for enr in enrollments:
        title = "Course"
        slug = str(enr.course_id)
        thumbnail_url = None
        level = None
        try:
            course = await fetch_course(enr.course_id)
            title = str(course.get("title", title))
            slug = str(course.get("slug", slug))
            thumbnail_url = course.get("thumbnail_url")
            level = course.get("level")
        except ProblemException:
            pass

        items.append(
            EnrollmentCourseItem(
                enrollment_id=enr.id,
                course_id=enr.course_id,
                course_title=title,
                course_slug=slug,
                thumbnail_url=thumbnail_url,
                level=level,
                progress_pct=enr.progress_pct,
                enrolled_at=enr.enrolled_at,
                completed_at=enr.completed_at,
                certificate_code=enr.certificate.verification_code if enr.certificate else None,
                certificate_pdf_url=enr.certificate.pdf_url if enr.certificate else None,
            )
        )
    return items


@router.get("/courses/{course_id}/learn", response_model=CourseLearnResponse)
async def get_course_player_data(
    course_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CourseLearnResponse:
    stmt = (
        select(Enrollment)
        .options(
            selectinload(Enrollment.lecture_progress),
            selectinload(Enrollment.certificate),
        )
        .where(Enrollment.user_id == current_user.id, Enrollment.course_id == course_id)
    )
    enrollment = (await db.execute(stmt)).scalar_one_or_none()
    if enrollment is None:
        raise ProblemException(
            status_code=status.HTTP_403_FORBIDDEN,
            title="Forbidden",
            detail="You must be enrolled in this course to access its learning content.",
        )

    course = await fetch_course(course_id)
    progress_map = {p.lecture_id: p for p in enrollment.lecture_progress}
    lecture_ids = extract_lecture_ids(course)

    quiz_map: dict[uuid.UUID, Quiz] = {}
    if lecture_ids:
        quizzes = list(
            (await db.execute(select(Quiz).where(Quiz.lecture_id.in_(lecture_ids))))
            .scalars()
            .all()
        )
        quiz_map = {q.lecture_id: q for q in quizzes}

    # The HLS bucket is private, so the unsigned video_hls_url can never play. Fetched
    # together, so that a media-service outage costs one timeout, not one per lecture.
    videos = {
        uuid.UUID(str(lec["id"])): str(lec["media_id"])
        for sec in course.get("sections", [])
        for lec in sec.get("lectures", [])
        if lec.get("content_type") == "VID" and lec.get("media_id")
    }
    signed_urls = await asyncio.gather(
        *(
            fetch_signed_stream_url(
                media_id, user_id=current_user.id, course_id=course_id, lecture_id=video_lecture_id
            )
            for video_lecture_id, media_id in videos.items()
        )
    )
    stream_urls = dict(zip(videos, signed_urls, strict=True))

    sections_out: list[LearnSectionItem] = []
    for sec in sorted(course.get("sections", []), key=lambda s: s.get("sort_order", 0)):
        lectures_out: list[LearnLectureItem] = []
        for lec in sorted(sec.get("lectures", []), key=lambda l: l.get("sort_order", 0)):
            lid = uuid.UUID(str(lec["id"]))
            prog = progress_map.get(lid)
            media_id_str = str(lec["media_id"]) if lec.get("media_id") else None

            stream_url = stream_urls[lid] if lid in stream_urls else lec.get("video_hls_url")

            quiz_obj = quiz_map.get(lid)
            quiz_public = None
            if quiz_obj is not None:
                quiz_public = QuizPublicResponse(
                    id=quiz_obj.id,
                    lecture_id=quiz_obj.lecture_id,
                    passing_score=quiz_obj.passing_score,
                    questions=[
                        QuizQuestionPublic(
                            id=str(q["id"]),
                            question=str(q["question"]),
                            options=[str(o) for o in q.get("options", [])],
                        )
                        for q in (quiz_obj.questions_payload or [])
                    ],
                )

            lectures_out.append(
                LearnLectureItem(
                    id=lid,
                    section_id=uuid.UUID(str(lec["section_id"])),
                    title=str(lec["title"]),
                    content_type=str(lec["content_type"]),
                    article_content=lec.get("article_content"),
                    media_id=uuid.UUID(media_id_str) if media_id_str else None,
                    stream_url=stream_url,
                    duration_sec=int(lec.get("duration_sec", 0)),
                    is_free_preview=bool(lec.get("is_free_preview", False)),
                    sort_order=int(lec.get("sort_order", 0)),
                    watched_seconds=prog.watched_seconds if prog else 0,
                    is_completed=prog.is_completed if prog else False,
                    last_watched_at=prog.last_watched_at if prog else None,
                    quiz=quiz_public,
                )
            )
        sections_out.append(
            LearnSectionItem(
                id=uuid.UUID(str(sec["id"])),
                title=str(sec["title"]),
                sort_order=int(sec.get("sort_order", 0)),
                lectures=lectures_out,
            )
        )

    return CourseLearnResponse(
        enrollment_id=enrollment.id,
        course_id=enrollment.course_id,
        course_title=str(course.get("title", "")),
        course_slug=str(course.get("slug", "")),
        progress_pct=enrollment.progress_pct,
        enrolled_at=enrollment.enrolled_at,
        completed_at=enrollment.completed_at,
        certificate=(
            CertificateSummary.model_validate(enrollment.certificate)
            if enrollment.certificate
            else None
        ),
        sections=sections_out,
    )


@router.put(
    "/enrollments/{enrollment_id}/lectures/{lecture_id}/progress",
    response_model=ProgressUpdateResponse,
)
async def update_lecture_progress(
    enrollment_id: uuid.UUID,
    lecture_id: uuid.UUID,
    payload: ProgressUpdateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProgressUpdateResponse:
    enrollment = (
        await db.execute(select(Enrollment).where(Enrollment.id == enrollment_id))
    ).scalar_one_or_none()
    if enrollment is None:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"Enrollment {enrollment_id} was not found.",
        )
    if enrollment.user_id != current_user.id:
        raise ProblemException(
            status_code=status.HTTP_403_FORBIDDEN,
            title="Forbidden",
            detail="You do not own this enrollment.",
        )

    course = await fetch_course(enrollment.course_id)
    if lecture_id not in set(extract_lecture_ids(course)):
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"Lecture {lecture_id} does not belong to enrolled course {enrollment.course_id}.",
        )

    prog, cert = await update_lecture_progress_and_certificate(
        db,
        enrollment,
        course,
        lecture_id,
        watched_seconds=payload.watched_seconds,
        is_completed=payload.is_completed,
    )

    return ProgressUpdateResponse(
        enrollment_id=enrollment.id,
        lecture_id=lecture_id,
        watched_seconds=prog.watched_seconds,
        is_completed=prog.is_completed,
        progress_pct=enrollment.progress_pct,
        completed_at=enrollment.completed_at,
        certificate=CertificateSummary.model_validate(cert) if cert else None,
    )


@router.post("/lectures/{lecture_id}/quiz/submit", response_model=QuizSubmitResponse)
async def submit_quiz(
    lecture_id: uuid.UUID,
    payload: QuizSubmitRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> QuizSubmitResponse:
    quiz = (
        await db.execute(select(Quiz).where(Quiz.lecture_id == lecture_id))
    ).scalar_one_or_none()
    if quiz is None:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"No quiz exists for lecture {lecture_id}.",
        )

    enrollments = list(
        (
            await db.execute(
                select(Enrollment).where(Enrollment.user_id == current_user.id)
            )
        )
        .scalars()
        .all()
    )
    matched_enrollment: Enrollment | None = None
    matched_course: dict | None = None
    for enr in enrollments:
        try:
            course = await fetch_course(enr.course_id)
        except ProblemException:
            continue
        if lecture_id in set(extract_lecture_ids(course)):
            matched_enrollment = enr
            matched_course = course
            break

    if matched_enrollment is None or matched_course is None:
        raise ProblemException(
            status_code=status.HTTP_403_FORBIDDEN,
            title="Forbidden",
            detail="You must be enrolled in the course containing this quiz lecture.",
        )

    questions = quiz.questions_payload or []
    total_questions = len(questions)
    correct_count = 0
    for q in questions:
        qid = str(q["id"])
        if payload.answers.get(qid) == int(q["correct_index"]):
            correct_count += 1

    score = int(round((correct_count / total_questions) * 100)) if total_questions > 0 else 0
    passed = score >= quiz.passing_score

    cert = None
    if passed:
        _, cert = await update_lecture_progress_and_certificate(
            db,
            matched_enrollment,
            matched_course,
            lecture_id,
            is_completed=True,
        )
    else:
        existing_prog = (
            await db.execute(
                select(LectureProgress).where(
                    LectureProgress.enrollment_id == matched_enrollment.id,
                    LectureProgress.lecture_id == lecture_id,
                )
            )
        ).scalar_one_or_none()
        if existing_prog and existing_prog.is_completed:
            passed_previously = True
        else:
            passed_previously = False
        return QuizSubmitResponse(
            lecture_id=lecture_id,
            score=score,
            passing_score=quiz.passing_score,
            passed=False,
            correct_count=correct_count,
            total_questions=total_questions,
            lecture_completed=passed_previously,
            progress_pct=matched_enrollment.progress_pct,
            certificate=None,
        )

    return QuizSubmitResponse(
        lecture_id=lecture_id,
        score=score,
        passing_score=quiz.passing_score,
        passed=True,
        correct_count=correct_count,
        total_questions=total_questions,
        lecture_completed=True,
        progress_pct=matched_enrollment.progress_pct,
        certificate=CertificateSummary.model_validate(cert) if cert else None,
    )


async def _require_lecture_owner(lecture_id: uuid.UUID, user: CurrentUser) -> None:
    owner_id = await fetch_lecture_instructor_id(lecture_id)
    if user.role != "ADMIN" and owner_id != user.id:
        raise ProblemException(
            status_code=status.HTTP_403_FORBIDDEN,
            title="Forbidden",
            detail="You do not own the course containing this lecture.",
        )


@router.get("/lectures/{lecture_id}/quiz", response_model=QuizEditorResponse)
async def get_quiz_for_editing(
    lecture_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_instructor_or_admin),
    db: AsyncSession = Depends(get_db),
) -> QuizEditorResponse:
    await _require_lecture_owner(lecture_id, current_user)
    quiz = (
        await db.execute(select(Quiz).where(Quiz.lecture_id == lecture_id))
    ).scalar_one_or_none()
    if quiz is None:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"No quiz exists for lecture {lecture_id}.",
        )
    return QuizEditorResponse(
        lecture_id=quiz.lecture_id,
        passing_score=quiz.passing_score,
        questions=quiz.questions_payload or [],
    )


@router.put("/lectures/{lecture_id}/quiz", response_model=QuizPublicResponse)
async def upsert_quiz(
    lecture_id: uuid.UUID,
    payload: QuizUpsertRequest,
    current_user: CurrentUser = Depends(require_instructor_or_admin),
    db: AsyncSession = Depends(get_db),
) -> QuizPublicResponse:
    await _require_lecture_owner(lecture_id, current_user)

    quiz = (
        await db.execute(select(Quiz).where(Quiz.lecture_id == lecture_id))
    ).scalar_one_or_none()

    serialized_questions = [q.model_dump() for q in payload.questions_payload]
    if quiz is None:
        quiz = Quiz(
            lecture_id=lecture_id,
            questions_payload=serialized_questions,
            passing_score=payload.passing_score,
        )
    else:
        quiz.questions_payload = serialized_questions
        quiz.passing_score = payload.passing_score

    db.add(quiz)
    await db.commit()
    await db.refresh(quiz)

    return QuizPublicResponse(
        id=quiz.id,
        lecture_id=quiz.lecture_id,
        passing_score=quiz.passing_score,
        questions=[
            QuizQuestionPublic(
                id=str(q["id"]),
                question=str(q["question"]),
                options=[str(o) for o in q.get("options", [])],
            )
            for q in quiz.questions_payload
        ],
    )
