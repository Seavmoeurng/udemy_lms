"""End-to-end integration test across all 5 Udemy-clone microservices via the Nginx API Gateway."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.parse
import uuid
from typing import Any, Callable, TypeVar

import httpx

T = TypeVar("T")

BASE_URL = os.getenv("E2E_API_URL", "http://localhost:8000/api/v1").rstrip("/")
FRONTEND_ORIGIN = os.getenv("E2E_FRONTEND_ORIGIN", "http://localhost:3000")
MINIO_CONNECT_HOST = os.getenv("E2E_MINIO_CONNECT_HOST", "").strip()
SAMPLE_MP4_ENV = os.getenv("E2E_SAMPLE_MP4", "").strip()


def log(step: str, message: str) -> None:
    print(f"[{step}] {message}", flush=True)


def decode_jwt_payload(token: str) -> dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 3:
        raise AssertionError(f"Invalid JWT format (expected 3 segments, got {len(parts)}).")
    payload_b64 = parts[1]
    padding = "=" * (-len(payload_b64) % 4)
    decoded = base64.urlsafe_b64decode(payload_b64 + padding).decode("utf-8")
    return json.loads(decoded)


def assert_cors(resp: httpx.Response, expected_origin: str = FRONTEND_ORIGIN) -> None:
    allow_origins = resp.headers.get_list("access-control-allow-origin")
    if allow_origins != [expected_origin]:
        raise AssertionError(
            f"Expected single Access-Control-Allow-Origin=[{expected_origin!r}] "
            f"on {resp.request.method} {resp.request.url}, got {allow_origins!r}"
        )
    creds = resp.headers.get("access-control-allow-credentials", "").lower()
    if creds != "true":
        raise AssertionError(
            f"Expected Access-Control-Allow-Credentials='true' on "
            f"{resp.request.method} {resp.request.url}, got {creds!r}"
        )


def assert_status(resp: httpx.Response, expected: int, context: str) -> None:
    if resp.status_code != expected:
        raise AssertionError(
            f"{context}: expected HTTP {expected}, got {resp.status_code}. Body: {resp.text}"
        )


def api_headers(token: str | None = None) -> dict[str, str]:
    headers = {"Origin": FRONTEND_ORIGIN}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def minio_request(
    client: httpx.Client,
    method: str,
    presigned_url: str,
    **kwargs: Any,
) -> httpx.Response:
    """Send a pre-signed MinIO request, optionally routing TCP to MINIO_CONNECT_HOST with SigV4 Host preserved."""
    req_headers = dict(kwargs.pop("headers", {}) or {})
    target_url = presigned_url

    if MINIO_CONNECT_HOST:
        parsed = urllib.parse.urlsplit(presigned_url)
        if parsed.netloc in {"localhost:9000", "127.0.0.1:9000"}:
            req_headers.setdefault("Host", parsed.netloc)
            target_url = urllib.parse.urlunsplit(
                (parsed.scheme, MINIO_CONNECT_HOST, parsed.path, parsed.query, parsed.fragment)
            )

    return client.request(method, target_url, headers=req_headers, **kwargs)


def fetch_playlist(client: httpx.Client, url: str, context: str) -> list[str]:
    """Fetch an HLS playlist the way a browser does and return the URIs it lists."""
    parsed = urllib.parse.urlsplit(url)
    api_root = BASE_URL.removesuffix("/api/v1")
    resp = client.get(f"{api_root}{parsed.path}?{parsed.query}", headers=api_headers())
    assert_status(resp, 200, context)
    assert_cors(resp)
    assert resp.text.startswith("#EXTM3U"), resp.text[:200]
    uris = [ln for ln in resp.text.splitlines() if ln.strip() and not ln.startswith("#")]
    assert uris, f"{context}: playlist lists no URIs"
    return uris


def poll_until(
    description: str,
    fn: Callable[[], T | None],
    *,
    timeout: float = 60.0,
    interval: float = 1.5,
) -> T:
    deadline = time.monotonic() + timeout
    last_exc: Exception | None = None
    while time.monotonic() < deadline:
        try:
            result = fn()
            if result:
                return result
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
        time.sleep(interval)

    detail = f" (last error: {last_exc})" if last_exc else ""
    raise AssertionError(f"Timed out after {timeout:.0f}s waiting for: {description}{detail}")


def load_or_generate_sample_mp4() -> bytes:
    if SAMPLE_MP4_ENV:
        if not os.path.isfile(SAMPLE_MP4_ENV):
            raise AssertionError(f"E2E_SAMPLE_MP4 points to missing file: {SAMPLE_MP4_ENV}")
        with open(SAMPLE_MP4_ENV, "rb") as fh:
            data = fh.read()
        if len(data) <= 1000:
            raise AssertionError(f"Sample MP4 at {SAMPLE_MP4_ENV} is unexpectedly small ({len(data)} bytes).")
        return data

    tmp_path = os.path.join(tempfile.gettempdir(), "sample.mp4")
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc=duration=3:size=640x360:rate=24",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        tmp_path,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise AssertionError(
            f"ffmpeg failed to generate sample MP4 (rc={proc.returncode}): {proc.stderr}"
        )
    with open(tmp_path, "rb") as fh:
        data = fh.read()
    if len(data) <= 1000:
        raise AssertionError(f"Generated sample MP4 is unexpectedly small ({len(data)} bytes).")
    return data


def pick_category_id(categories: list[dict[str, Any]]) -> str:
    if not categories:
        raise AssertionError("GET /categories returned an empty list.")
    for cat in categories:
        children = cat.get("children") or []
        if children:
            return str(children[0]["id"])
    return str(categories[0]["id"])


def main() -> int:
    run_tag = f"e2e-{uuid.uuid4().hex[:8]}"
    course_title = f"E2E Microservices Mastery {run_tag}"
    log("INIT", f"Running E2E microservices suite against {BASE_URL} (tag={run_tag})")

    with (
        httpx.Client(timeout=30.0) as api,
        httpx.Client(timeout=60.0) as storage_client,
    ):
        # ------------------------------------------------------------------
        # Step 0: Gateway CORS preflight checks
        # ------------------------------------------------------------------
        for path, method in (
            ("/courses", "GET"),
            ("/media/presign-upload", "POST"),
            ("/cart/items", "POST"),
            ("/certificates/TEST", "GET"),
        ):
            opt_resp = api.request(
                "OPTIONS",
                f"{BASE_URL}{path}",
                headers={
                    "Origin": FRONTEND_ORIGIN,
                    "Access-Control-Request-Method": method,
                    "Access-Control-Request-Headers": "Authorization, Content-Type",
                },
            )
            assert_status(opt_resp, 204, f"CORS preflight {path}")
            assert_cors(opt_resp)
        log("STEP 0", "Gateway CORS preflight checks passed across all service route groups.")

        # ------------------------------------------------------------------
        # Step 1: Identity Service - Instructor login & JWT verification
        # ------------------------------------------------------------------
        inst_login = api.post(
            f"{BASE_URL}/auth/login",
            headers=api_headers(),
            json={"email": "instructor1@udemy-clone.local", "password": "Teach123!"},
        )
        assert_status(inst_login, 200, "Instructor login")
        assert_cors(inst_login)
        inst_payload = inst_login.json()
        inst_token = inst_payload["access_token"]
        inst_claims = decode_jwt_payload(inst_token)
        assert inst_claims.get("role") == "INSTRUCTOR", f"Unexpected JWT role: {inst_claims}"
        assert inst_claims.get("email") == "instructor1@udemy-clone.local", inst_claims
        uuid.UUID(str(inst_claims["sub"]))

        me_resp = api.get(f"{BASE_URL}/users/me", headers=api_headers(inst_token))
        assert_status(me_resp, 200, "GET /users/me")
        assert_cors(me_resp)
        assert me_resp.json().get("role") == "INSTRUCTOR"
        log("STEP 1", f"Identity Service verified Instructor JWT (sub={inst_claims['sub']}).")

        # ------------------------------------------------------------------
        # Step 2: Catalog & Media Services - Draft -> Section -> Presign -> Upload -> Transcode -> Submit
        # ------------------------------------------------------------------
        cat_resp = api.get(f"{BASE_URL}/categories", headers=api_headers())
        assert_status(cat_resp, 200, "GET /categories")
        assert_cors(cat_resp)
        category_id = pick_category_id(cat_resp.json())

        create_course_resp = api.post(
            f"{BASE_URL}/instructor/courses",
            headers=api_headers(inst_token),
            json={
                "title": course_title,
                "category_id": category_id,
                "subtitle": f"Automated end-to-end verification run {run_tag}",
                "description": f"Full distributed pipeline verification for {run_tag}.",
                "language": "English",
                "price": "99.99",
                "level": "INT",
            },
        )
        assert_status(create_course_resp, 201, "Create draft course")
        assert_cors(create_course_resp)
        course = create_course_resp.json()
        course_id = str(course["id"])
        course_slug = str(course["slug"])
        assert course["status"] == "DRAFT", f"Expected DRAFT course, got {course['status']}"

        sec_resp = api.post(
            f"{BASE_URL}/instructor/courses/{course_id}/sections",
            headers=api_headers(inst_token),
            json={"title": "Section 1: Distributed Media Pipeline"},
        )
        assert_status(sec_resp, 200, "Create Section 1")
        assert_cors(sec_resp)
        sections = sec_resp.json()
        assert len(sections) == 1
        section_id = str(sections[0]["id"])

        presign_resp = api.post(
            f"{BASE_URL}/media/presign-upload",
            headers=api_headers(inst_token),
        )
        assert_status(presign_resp, 200, "Presign upload URL")
        assert_cors(presign_resp)
        presign_data = presign_resp.json()
        media_id = str(presign_data["media_id"])
        upload_url = str(presign_data["upload_url"])
        object_key = str(presign_data["object_key"])

        lec_resp = api.post(
            f"{BASE_URL}/instructor/sections/{section_id}/lectures",
            headers=api_headers(inst_token),
            json={
                "title": "Lecture 1: HLS Transcoding Demo",
                "content_type": "VID",
                "media_id": media_id,
                "is_free_preview": True,
            },
        )
        assert_status(lec_resp, 201, "Create Video Lecture 1")
        assert_cors(lec_resp)
        lecture = lec_resp.json()
        lecture_id = str(lecture["id"])
        assert str(lecture["media_id"]) == media_id

        mp4_bytes = load_or_generate_sample_mp4()
        put_resp = minio_request(
            storage_client,
            "PUT",
            upload_url,
            content=mp4_bytes,
            headers={"Content-Type": "video/mp4"},
        )
        assert_status(put_resp, 200, "Upload MP4 to MinIO pre-signed URL")

        done_resp = api.post(
            f"{BASE_URL}/media/{media_id}/done",
            headers=api_headers(inst_token),
            json={"object_key": object_key},
        )
        assert_status(done_resp, 202, "Trigger /media/{id}/done")
        assert_cors(done_resp)
        assert done_resp.json().get("status") == "queued"

        def _check_transcoded_lecture() -> dict[str, Any] | None:
            r = api.get(
                f"{BASE_URL}/instructor/courses/{course_id}",
                headers=api_headers(inst_token),
            )
            assert_status(r, 200, "Poll instructor course detail")
            data = r.json()
            for sec in data.get("sections", []):
                for lec in sec.get("lectures", []):
                    if str(lec["id"]) == lecture_id and lec.get("video_hls_url"):
                        return lec
            return None

        transcoded_lec = poll_until(
            f"FFmpeg HLS transcoding & RabbitMQ MediaTranscoded sync for lecture {lecture_id}",
            _check_transcoded_lecture,
            timeout=90.0,
            interval=2.0,
        )
        assert str(transcoded_lec["video_hls_url"]).endswith("master.m3u8"), transcoded_lec
        assert int(transcoded_lec.get("duration_sec", 0)) >= 2, transcoded_lec

        stream_url_resp = api.get(
            f"{BASE_URL}/lectures/{media_id}/stream-url",
            headers=api_headers(inst_token),
        )
        assert_status(stream_url_resp, 200, "GET /lectures/{media_id}/stream-url")
        assert_cors(stream_url_resp)
        signed_stream_url = str(stream_url_resp.json()["stream_url"])

        # Not published yet, so only the owner may stream it, through either route.
        inst2_login = api.post(
            f"{BASE_URL}/auth/login",
            headers=api_headers(),
            json={"email": "instructor2@udemy-clone.local", "password": "Teach123!"},
        )
        assert_status(inst2_login, 200, "Second instructor login")
        inst2_token = inst2_login.json()["access_token"]
        for route in ("lectures", "media"):
            stream_path = f"{BASE_URL}/{route}/{media_id}/stream-url"
            assert_status(api.get(stream_path, headers=api_headers()), 401, f"Anonymous {route} stream-url")
            assert_status(
                api.get(stream_path, headers=api_headers(inst2_token)), 403, f"Non-owner {route} stream-url"
            )
        overwrite_resp = api.post(
            f"{BASE_URL}/media/{media_id}/done",
            headers=api_headers(inst2_token),
            json={"object_key": object_key},
        )
        assert_status(overwrite_resp, 403, "Non-owner must not replace another instructor's video")

        quiz_resp = api.put(
            f"{BASE_URL}/lectures/{lecture_id}/quiz",
            headers=api_headers(inst2_token),
            json={
                "passing_score": 80,
                "questions_payload": [
                    {"id": "q1", "question": "Hijacked?", "options": ["Yes", "No"], "correct_index": 0}
                ],
            },
        )
        assert_status(quiz_resp, 403, "Non-owner must not write another instructor's quiz")
        quiz_read = api.get(f"{BASE_URL}/lectures/{lecture_id}/quiz", headers=api_headers(inst2_token))
        assert_status(quiz_read, 403, "Non-owner must not read another instructor's quiz answers")
        bad_quiz = api.put(
            f"{BASE_URL}/lectures/{lecture_id}/quiz",
            headers=api_headers(inst_token),
            json={
                "questions_payload": [
                    {"id": "q1", "question": "Unanswerable?", "options": ["Yes", "No"], "correct_index": 2}
                ]
            },
        )
        assert_status(bad_quiz, 422, "Quiz whose correct answer is not an option")

        # Follow master -> renditions -> segments, exactly as a player would.
        variants = fetch_playlist(api, signed_stream_url, "Fetch signed HLS master.m3u8")
        assert len(variants) == 2, f"Expected 720p and 480p renditions, got {variants}"
        for variant_url in variants:
            for segment_url in fetch_playlist(api, variant_url, "Fetch signed HLS rendition"):
                seg_resp = minio_request(storage_client, "GET", segment_url)
                assert_status(seg_resp, 200, "Fetch signed HLS segment")
                assert seg_resp.content[:1] == b"\x47", "Segment is not MPEG-TS"

        unsigned_resp = api.get(f"{BASE_URL}/media/{media_id}/hls/master.m3u8", headers=api_headers())
        assert_status(unsigned_resp, 403, "Unsigned HLS playlist must be rejected")

        submit_resp = api.post(
            f"{BASE_URL}/instructor/courses/{course_id}/submit",
            headers=api_headers(inst_token),
        )
        assert_status(submit_resp, 200, "Submit course for review")
        assert_cors(submit_resp)
        assert submit_resp.json()["status"] == "REV"
        log(
            "STEP 2",
            f"Catalog & Media verified: course={course_id}, media={media_id}, "
            f"hls={transcoded_lec['video_hls_url']}, duration={transcoded_lec['duration_sec']}s, status=REV.",
        )

        # ------------------------------------------------------------------
        # Step 3: Admin Moderation - Approve & Verify Search Visibility
        # ------------------------------------------------------------------
        admin_login = api.post(
            f"{BASE_URL}/auth/login",
            headers=api_headers(),
            json={"email": "admin@udemy-clone.local", "password": "Admin123!"},
        )
        assert_status(admin_login, 200, "Admin login")
        assert_cors(admin_login)
        admin_token = admin_login.json()["access_token"]
        admin_claims = decode_jwt_payload(admin_token)
        assert admin_claims.get("role") == "ADMIN", admin_claims

        pending_resp = api.get(
            f"{BASE_URL}/admin/courses/pending",
            headers=api_headers(admin_token),
        )
        assert_status(pending_resp, 200, "GET /admin/courses/pending")
        assert_cors(pending_resp)
        pending_ids = {str(item["id"]) for item in pending_resp.json()}
        assert course_id in pending_ids, f"Course {course_id} missing from pending moderation list"

        approve_resp = api.patch(
            f"{BASE_URL}/admin/courses/{course_id}/review",
            headers=api_headers(admin_token),
            json={"action": "APPROVE", "feedback": f"Approved in {run_tag}"},
        )
        assert_status(approve_resp, 200, "Admin approve course")
        assert_cors(approve_resp)
        assert approve_resp.json()["status"] == "PUB"

        search_resp = api.get(
            f"{BASE_URL}/courses",
            headers=api_headers(),
            params={"q": run_tag},
        )
        assert_status(search_resp, 200, "GET /courses?q=...")
        assert_cors(search_resp)
        search_items = search_resp.json().get("items", [])
        assert any(str(item["id"]) == course_id and item["status"] == "PUB" for item in search_items), (
            f"Course {course_id} not found in public search results: {search_items}"
        )

        public_detail_resp = api.get(f"{BASE_URL}/courses/{course_slug}", headers=api_headers())
        assert_status(public_detail_resp, 200, "GET /courses/{slug}")
        assert_cors(public_detail_resp)
        pub_sections = public_detail_resp.json().get("sections", [])
        assert pub_sections and pub_sections[0]["lectures"][0].get("video_hls_url"), pub_sections
        log("STEP 3", f"Admin Moderation verified: course={course_id} approved (PUB) and searchable.")

        # ------------------------------------------------------------------
        # Step 4: Order & Payment Service - Cart -> INSTRUCTOR97 -> Checkout -> Webhook -> Paid
        # ------------------------------------------------------------------
        stu_login = api.post(
            f"{BASE_URL}/auth/login",
            headers=api_headers(),
            json={"email": "student1@udemy-clone.local", "password": "Learn123!"},
        )
        assert_status(stu_login, 200, "Student login")
        assert_cors(stu_login)
        stu_token = stu_login.json()["access_token"]
        stu_claims = decode_jwt_payload(stu_token)
        assert stu_claims.get("role") == "STUDENT", stu_claims

        existing_cart_resp = api.get(f"{BASE_URL}/cart", headers=api_headers(stu_token))
        assert_status(existing_cart_resp, 200, "GET /cart pre-clean")
        for existing_item in existing_cart_resp.json().get("items", []):
            del_resp = api.delete(
                f"{BASE_URL}/cart/items/{existing_item['course_id']}",
                headers=api_headers(stu_token),
            )
            assert_status(del_resp, 200, "DELETE stale cart item")

        add_cart_resp = api.post(
            f"{BASE_URL}/cart/items",
            headers=api_headers(stu_token),
            json={"course_id": course_id},
        )
        assert_status(add_cart_resp, 201, "POST /cart/items")
        assert_cors(add_cart_resp)
        cart_data = add_cart_resp.json()
        assert len(cart_data["items"]) == 1
        assert abs(float(cart_data["subtotal"]) - 99.99) < 0.01

        coupon_resp = api.post(
            f"{BASE_URL}/coupons/validate",
            headers=api_headers(stu_token),
            json={"code": "INSTRUCTOR97"},
        )
        assert_status(coupon_resp, 200, "POST /coupons/validate")
        assert_cors(coupon_resp)
        coupon_data = coupon_resp.json()
        assert coupon_data["valid"] is True
        assert coupon_data["code"] == "INSTRUCTOR97"
        assert coupon_data["discount_pct"] == 30
        assert coupon_data["is_instructor_referral"] is True
        assert abs(float(coupon_data["instructor_share_pct"]) - 97.0) < 0.01
        assert abs(float(coupon_data["cart"]["total"]) - 69.99) < 0.01

        checkout_resp = api.post(
            f"{BASE_URL}/orders/checkout",
            headers=api_headers(stu_token),
            json={},
        )
        assert_status(checkout_resp, 201, "POST /orders/checkout")
        assert_cors(checkout_resp)
        order = checkout_resp.json()["order"]
        order_id = str(order["id"])
        assert order["status"] == "PEND", order
        assert abs(float(order["total_amount"]) - 69.99) < 0.01, order
        assert order["items"][0]["coupon_code"] == "INSTRUCTOR97", order
        assert abs(float(order["items"][0]["instructor_share_pct"]) - 97.0) < 0.01, order

        webhook_resp = api.post(
            f"{BASE_URL}/webhooks/payment",
            headers=api_headers(),
            json={"order_id": order_id, "payment_provider_id": f"e2e_sandbox_{run_tag}"},
        )
        assert_status(webhook_resp, 401, "Unsigned POST /webhooks/payment must be rejected")
        assert_cors(webhook_resp)

        pay_resp = api.post(f"{BASE_URL}/orders/{order_id}/mock-pay", headers=api_headers(stu_token))
        assert_status(pay_resp, 200, "POST /orders/{id}/mock-pay (sandbox)")
        assert_cors(pay_resp)
        paid_order = pay_resp.json()["order"]
        assert paid_order["status"] == "PAID", paid_order

        post_cart_resp = api.get(f"{BASE_URL}/cart", headers=api_headers(stu_token))
        assert_status(post_cart_resp, 200, "GET /cart after payment")
        assert_cors(post_cart_resp)
        assert post_cart_resp.json()["items"] == [], post_cart_resp.json()
        assert float(post_cart_resp.json()["total"]) == 0.0, post_cart_resp.json()
        log(
            "STEP 4",
            f"Order & Payment verified: order={order_id}, total=$69.99, share=97%, status=PAID, cart cleared.",
        )

        # ------------------------------------------------------------------
        # Step 5: Learning & Certificate Service - Auto-enroll -> Learn -> Complete -> PDF Cert
        # ------------------------------------------------------------------
        def _check_enrollment() -> dict[str, Any] | None:
            r = api.get(f"{BASE_URL}/enrollments/me", headers=api_headers(stu_token))
            assert_status(r, 200, "Poll GET /enrollments/me")
            assert_cors(r)
            for item in r.json():
                if str(item["course_id"]) == course_id:
                    return item
            return None

        enrollment_item = poll_until(
            f"RabbitMQ OrderPaid auto-enrollment for student in course {course_id}",
            _check_enrollment,
            timeout=30.0,
            interval=1.0,
        )
        enrollment_id = str(enrollment_item["enrollment_id"])

        learn_resp = api.get(
            f"{BASE_URL}/courses/{course_id}/learn",
            headers=api_headers(stu_token),
        )
        assert_status(learn_resp, 200, "GET /courses/{id}/learn")
        assert_cors(learn_resp)
        learn_data = learn_resp.json()
        assert str(learn_data["enrollment_id"]) == enrollment_id
        learn_sections = learn_data.get("sections") or []
        assert len(learn_sections) == 1 and len(learn_sections[0]["lectures"]) == 1
        learn_lecture = learn_sections[0]["lectures"][0]
        assert str(learn_lecture["id"]) == lecture_id
        assert learn_lecture.get("stream_url"), "Expected non-empty signed stream_url on /learn"

        prog_resp = api.put(
            f"{BASE_URL}/enrollments/{enrollment_id}/lectures/{lecture_id}/progress",
            headers=api_headers(stu_token),
            json={"watched_seconds": 3, "is_completed": True},
        )
        assert_status(prog_resp, 200, "PUT lecture progress 100%")
        assert_cors(prog_resp)
        prog_data = prog_resp.json()
        assert prog_data["is_completed"] is True
        assert abs(float(prog_data["progress_pct"]) - 100.0) < 0.01, prog_data
        assert prog_data.get("completed_at") is not None, prog_data
        cert = prog_data.get("certificate")
        assert cert and cert.get("verification_code"), f"Certificate missing: {prog_data}"
        verification_code = str(cert["verification_code"])

        cert_resp = api.get(
            f"{BASE_URL}/certificates/{verification_code}",
            headers=api_headers(),
        )
        assert_status(cert_resp, 200, "Public GET /certificates/{verification_code}")
        assert_cors(cert_resp)
        cert_data = cert_resp.json()
        assert cert_data["valid"] is True
        assert cert_data["verification_code"] == verification_code
        assert cert_data["course_title"] == course_title
        download_url = str(cert_data["download_url"])
        assert download_url

        pdf_resp = minio_request(storage_client, "GET", download_url)
        assert_status(pdf_resp, 200, "Download generated certificate PDF from MinIO")
        assert len(pdf_resp.content) > 500, f"PDF too small: {len(pdf_resp.content)} bytes"
        assert pdf_resp.content[:5] == b"%PDF-", f"Unexpected PDF magic header: {pdf_resp.content[:16]!r}"

        def _check_student_count() -> bool | None:
            r = api.get(
                f"{BASE_URL}/instructor/courses/{course_id}",
                headers=api_headers(inst_token),
            )
            assert_status(r, 200, "Check course total_students sync")
            if int(r.json().get("total_students", 0)) >= 1:
                return True
            return None

        poll_until(
            f"Catalog total_students increment via OrderPaid for course {course_id}",
            _check_student_count,
            timeout=20.0,
            interval=1.0,
        )

        log(
            "STEP 5",
            f"Learning & Certificate verified: enrollment={enrollment_id}, progress=100%, "
            f"cert={verification_code}, PDF={len(pdf_resp.content)} bytes.",
        )

    log("SUCCESS", "All E2E microservices assertions passed 100%.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"[FAILED] {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
