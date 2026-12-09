import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clients import fetch_user
from app.core.minio_client import upload_certificate_pdf
from app.core.pdf_cert import generate_certificate_pdf
from app.models.learning import Certificate, Enrollment, LectureProgress


def extract_lecture_ids(course_data: dict[str, Any]) -> list[uuid.UUID]:
    ids: list[uuid.UUID] = []
    for sec in course_data.get("sections", []):
        for lec in sec.get("lectures", []):
            ids.append(uuid.UUID(str(lec["id"])))
    return ids


async def update_lecture_progress_and_certificate(
    db: AsyncSession,
    enrollment: Enrollment,
    course_data: dict[str, Any],
    lecture_id: uuid.UUID,
    *,
    watched_seconds: int | None = None,
    is_completed: bool = False,
) -> tuple[LectureProgress, Certificate | None]:
    now = datetime.now(UTC)
    prog = (
        await db.execute(
            select(LectureProgress).where(
                LectureProgress.enrollment_id == enrollment.id,
                LectureProgress.lecture_id == lecture_id,
            )
        )
    ).scalar_one_or_none()

    if prog is None:
        prog = LectureProgress(
            enrollment_id=enrollment.id,
            lecture_id=lecture_id,
            watched_seconds=watched_seconds or 0,
            is_completed=is_completed,
            last_watched_at=now,
        )
        db.add(prog)
    else:
        if watched_seconds is not None and watched_seconds > prog.watched_seconds:
            prog.watched_seconds = watched_seconds
        if is_completed:
            prog.is_completed = True
        prog.last_watched_at = now
        db.add(prog)

    await db.flush()

    all_lecture_ids = extract_lecture_ids(course_data)
    all_progress = list(
        (
            await db.execute(
                select(LectureProgress).where(
                    LectureProgress.enrollment_id == enrollment.id
                )
            )
        )
        .scalars()
        .all()
    )

    if all_lecture_ids:
        completed_set = {p.lecture_id for p in all_progress if p.is_completed}
        completed_count = sum(1 for lid in all_lecture_ids if lid in completed_set)
        progress_pct = round((completed_count / len(all_lecture_ids)) * 100.0, 2)
    else:
        progress_pct = 100.0 if is_completed else enrollment.progress_pct

    enrollment.progress_pct = min(100.0, progress_pct)

    cert = (
        await db.execute(
            select(Certificate).where(Certificate.enrollment_id == enrollment.id)
        )
    ).scalar_one_or_none()

    if enrollment.progress_pct >= 100.0 and enrollment.completed_at is None:
        enrollment.completed_at = now
        if cert is None:
            user_info = await fetch_user(enrollment.user_id)
            student_name = str(user_info.get("full_name") or "Student")
            course_title = str(course_data.get("title") or "Course")
            verification_code = f"CERT-{secrets.token_hex(4).upper()}-{secrets.token_hex(3).upper()}"

            pdf_bytes = await run_in_threadpool(
                generate_certificate_pdf,
                student_name=student_name,
                course_title=course_title,
                verification_code=verification_code,
                issued_at=now,
            )
            pdf_url = await run_in_threadpool(
                upload_certificate_pdf,
                verification_code,
                pdf_bytes,
            )
            cert = Certificate(
                enrollment_id=enrollment.id,
                verification_code=verification_code,
                student_name=student_name,
                course_title=course_title,
                pdf_url=pdf_url,
                issued_at=now,
            )
            db.add(cert)

    db.add(enrollment)
    await db.commit()
    await db.refresh(prog)
    await db.refresh(enrollment)
    if cert is not None:
        await db.refresh(cert)

    return prog, cert
