"""Attach a playable demo clip to every seeded video lecture that has no video yet.

Uses the public API only: each instructor uploads the MP4 once, then queues a transcode
of it for each of their lectures.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

BASE_URL = os.getenv("E2E_API_URL", "http://localhost:8000/api/v1").rstrip("/")
INSTRUCTORS = ("instructor1@udemy-clone.local", "instructor2@udemy-clone.local")
PASSWORD = "Teach123!"
TIMEOUT_SECONDS = 600


def generate_clip() -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "demo.mp4"
        subprocess.run(
            [
                "ffmpeg", "-v", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=duration=30:size=1280x720:rate=24",
                "-f", "lavfi", "-i", "sine=frequency=330:duration=30",
                "-af", "volume=0.1",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out),
            ],
            check=True,
        )
        return out.read_bytes()


def has_stream(client: httpx.Client, media_id: str, headers: dict[str, str]) -> bool:
    resp = client.get(f"{BASE_URL}/media/{media_id}/stream-url", headers=headers)
    if resp.status_code not in (200, 404):
        resp.raise_for_status()
    return resp.status_code == 200


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, help="MP4 to use instead of a generated test clip")
    args = parser.parse_args()

    with httpx.Client(timeout=60.0) as client:
        pending: dict[str, str] = {}
        owner_headers: dict[str, dict[str, str]] = {}
        for email in INSTRUCTORS:
            login = client.post(f"{BASE_URL}/auth/login", json={"email": email, "password": PASSWORD})
            login.raise_for_status()
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
            courses = client.get(f"{BASE_URL}/instructor/courses", headers=headers)
            courses.raise_for_status()
            for course in courses.json():
                detail = client.get(f"{BASE_URL}/instructor/courses/{course['id']}", headers=headers)
                detail.raise_for_status()
                for section in detail.json()["sections"]:
                    for lecture in section["lectures"]:
                        media_id = lecture.get("media_id")
                        if lecture["content_type"] != "VID" or not media_id:
                            continue
                        if not has_stream(client, media_id, headers):
                            pending[media_id] = f"{course['title']} / {lecture['title']}"
                            owner_headers[media_id] = headers

        if not pending:
            print("Every video lecture already has a video.")
            return 0

        try:
            clip = args.video.read_bytes() if args.video else generate_clip()
        except FileNotFoundError as exc:
            print(f"Not found: {exc.filename}. Install ffmpeg or pass --video FILE.", file=sys.stderr)
            return 1

        object_keys: dict[str, str] = {}
        for media_id in pending:
            headers = owner_headers[media_id]
            token = headers["Authorization"]
            if token not in object_keys:
                presign = client.post(f"{BASE_URL}/media/presign-upload", headers=headers)
                presign.raise_for_status()
                upload = presign.json()
                client.put(
                    upload["upload_url"], content=clip, headers={"Content-Type": "video/mp4"}
                ).raise_for_status()
                object_keys[token] = upload["object_key"]
            client.post(
                f"{BASE_URL}/media/{media_id}/done",
                headers=headers,
                json={"object_key": object_keys[token]},
            ).raise_for_status()
        print(f"Queued {len(pending)} lectures for transcoding...", flush=True)

        deadline = time.monotonic() + TIMEOUT_SECONDS
        while pending and time.monotonic() < deadline:
            for media_id in [m for m in pending if has_stream(client, m, owner_headers[m])]:
                print(f"  ready: {pending.pop(media_id)}", flush=True)
            if pending:
                time.sleep(2)

    if pending:
        print(f"Timed out waiting for {len(pending)} lectures; check the media-worker logs.", file=sys.stderr)
        return 1
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
