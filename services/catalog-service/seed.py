import asyncio
import uuid
from decimal import Decimal

import httpx
from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.session import AsyncSessionLocal, engine
from app.models.catalog import (
    Category,
    Course,
    CourseLevel,
    CourseStatus,
    Lecture,
    LectureContentType,
    Section,
)

CATEGORY_TREE = [
    {
        "name": "Web Development",
        "slug": "web-development",
        "children": [
            {"name": "Frontend Frameworks", "slug": "frontend-frameworks"},
            {"name": "Full-Stack Engineering", "slug": "full-stack-engineering"},
        ],
    },
    {
        "name": "Backend & Microservices",
        "slug": "backend-microservices",
        "children": [
            {"name": "Go & Distributed Systems", "slug": "go-distributed-systems"},
            {"name": "System Design", "slug": "system-design"},
        ],
    },
    {
        "name": "Cloud Computing",
        "slug": "cloud-computing",
        "children": [
            {"name": "AWS Architecture", "slug": "aws-architecture"},
            {"name": "Serverless & CloudOps", "slug": "serverless-cloudops"},
        ],
    },
    {
        "name": "Data Science & AI",
        "slug": "data-science-ai",
        "children": [
            {"name": "Python AI & LLMs", "slug": "python-ai-llms"},
            {"name": "Machine Learning Ops", "slug": "machine-learning-ops"},
        ],
    },
    {
        "name": "DevOps & Containers",
        "slug": "devops-containers",
        "children": [
            {"name": "Docker & Containers", "slug": "docker-containers"},
            {"name": "Kubernetes Orchestration", "slug": "kubernetes-orchestration"},
        ],
    },
]


async def resolve_instructor_ids() -> tuple[uuid.UUID, uuid.UUID]:
    settings = get_settings()
    base = settings.identity_service_url.rstrip("/")
    fallback_1 = uuid.UUID("11111111-1111-4111-8111-111111111111")
    fallback_2 = uuid.UUID("22222222-2222-4222-8222-222222222222")

    async def login_uid(email: str, password: str, fallback: uuid.UUID) -> uuid.UUID:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.post(
                    f"{base}/api/v1/auth/login",
                    json={"email": email, "password": password},
                )
                if resp.status_code == 200:
                    return uuid.UUID(str(resp.json()["user"]["id"]))
        except Exception:
            pass
        return fallback

    inst1 = await login_uid("instructor1@udemy-clone.local", "Teach123!", fallback_1)
    inst2 = await login_uid("instructor2@udemy-clone.local", "Teach123!", fallback_2)
    return inst1, inst2


async def seed() -> None:
    async with AsyncSessionLocal() as session:
        existing_cats = await session.scalar(select(func.count()).select_from(Category))
        existing_courses = await session.scalar(select(func.count()).select_from(Course))
        if (existing_cats and existing_cats > 0) or (existing_courses and existing_courses > 0):
            print(
                f"[seed] catalog_db already contains {existing_cats} categories and {existing_courses} courses; skipping seed."
            )
            return

        slug_to_cat: dict[str, Category] = {}
        for parent_def in CATEGORY_TREE:
            parent = Category(name=parent_def["name"], slug=parent_def["slug"])
            session.add(parent)
            await session.flush()
            slug_to_cat[parent.slug] = parent

            for child_def in parent_def["children"]:
                child = Category(
                    name=child_def["name"],
                    slug=child_def["slug"],
                    parent_id=parent.id,
                )
                session.add(child)
                await session.flush()
                slug_to_cat[child.slug] = child

        inst1_id, inst2_id = await resolve_instructor_ids()

        courses_data = [
            {
                "instructor_id": inst2_id,
                "category_slug": "full-stack-engineering",
                "title": "Next.js 14 App Router: Full-Stack Production Mastery",
                "slug": "nextjs-14-app-router-fullstack",
                "subtitle": "Build high-performance SSR, Server Actions, and streaming UIs with Next.js & TypeScript.",
                "description": "Master Next.js 14 App Router, React Server Components, edge caching, authentication flows, and containerized deployment.",
                "price": Decimal("69.99"),
                "level": CourseLevel.INT,
                "avg_rating": 4.8,
                "total_students": 1840,
                "thumbnail_url": "http://localhost:9000/thumbnails/nextjs-14-mastery.jpg",
                "sections": [
                    {
                        "title": "App Router Architecture & Server Components",
                        "lectures": [
                            ("Course Roadmap & Monorepo Setup", LectureContentType.VID, True, 360, "http://localhost:9000/hls-streams/nextjs/lec1/master.m3u8", None),
                            ("React Server Components vs Client Boundaries", LectureContentType.VID, False, 720, "http://localhost:9000/hls-streams/nextjs/lec2/master.m3u8", None),
                            ("Caching & Revalidation Deep Dive", LectureContentType.ART, False, 300, None, "# Next.js Caching Layers\n\nUnderstand Request Memoization, Data Cache, Full Route Cache, and Router Cache."),
                        ],
                    },
                    {
                        "title": "Mutations, Auth & Standalone Docker Builds",
                        "lectures": [
                            ("Server Actions & Optimistic UI", LectureContentType.VID, False, 840, "http://localhost:9000/hls-streams/nextjs/lec4/master.m3u8", None),
                            ("App Router Architecture Checkpoint", LectureContentType.QUIZ, False, 180, None, None),
                        ],
                    },
                ],
            },
            {
                "instructor_id": inst1_id,
                "category_slug": "go-distributed-systems",
                "title": "Microservices with Go, gRPC & RabbitMQ",
                "slug": "microservices-with-go-grpc",
                "subtitle": "Design resilient distributed backends using Go, Protocol Buffers, gRPC, and event-driven messaging.",
                "description": "Learn service boundaries, gRPC contracts, asynchronous workers, idempotent RabbitMQ consumers, and observability in Go.",
                "price": Decimal("89.99"),
                "level": CourseLevel.ADV,
                "avg_rating": 4.9,
                "total_students": 2410,
                "thumbnail_url": "http://localhost:9000/thumbnails/go-microservices.jpg",
                "sections": [
                    {
                        "title": "Protobuf Contracts & gRPC Services",
                        "lectures": [
                            ("Why gRPC for Internal Service Mesh", LectureContentType.VID, True, 420, "http://localhost:9000/hls-streams/go-grpc/lec1/master.m3u8", None),
                            ("Generating Go Stubs & Implementing Interceptors", LectureContentType.VID, False, 910, "http://localhost:9000/hls-streams/go-grpc/lec2/master.m3u8", None),
                        ],
                    },
                    {
                        "title": "Event-Driven Workers with RabbitMQ",
                        "lectures": [
                            ("Topic Exchanges, Dead-Letter Queues & Retries", LectureContentType.VID, False, 780, "http://localhost:9000/hls-streams/go-grpc/lec3/master.m3u8", None),
                            ("Distributed Transactions & Outbox Pattern", LectureContentType.ART, False, 350, None, "# Transactional Outbox\n\nGuarantee at-least-once event delivery without distributed two-phase commit."),
                        ],
                    },
                ],
            },
            {
                "instructor_id": inst1_id,
                "category_slug": "aws-architecture",
                "title": "AWS Cloud Solutions Architect Complete Guide",
                "slug": "aws-cloud-solutions-architect",
                "subtitle": "Architect highly available, fault-tolerant, and cost-optimized workloads on Amazon Web Services.",
                "description": "Hands-on AWS training covering IAM, VPC networking, ECS/EKS, RDS Multi-AZ, S3 object storage, CloudFront, and Terraform.",
                "price": Decimal("79.99"),
                "level": CourseLevel.INT,
                "avg_rating": 4.7,
                "total_students": 3120,
                "thumbnail_url": "http://localhost:9000/thumbnails/aws-architect.jpg",
                "sections": [
                    {
                        "title": "IAM, VPC & Multi-AZ Networking",
                        "lectures": [
                            ("AWS Well-Architected Framework Overview", LectureContentType.VID, True, 390, "http://localhost:9000/hls-streams/aws/lec1/master.m3u8", None),
                            ("Designing Public & Private Subnets with NAT Gateways", LectureContentType.VID, False, 860, "http://localhost:9000/hls-streams/aws/lec2/master.m3u8", None),
                        ],
                    },
                    {
                        "title": "Storage, CDN & Compute Scaling",
                        "lectures": [
                            ("S3 Pre-Signed URLs & CloudFront Signed Cookies", LectureContentType.VID, False, 690, "http://localhost:9000/hls-streams/aws/lec3/master.m3u8", None),
                            ("VPC & S3 Security Quiz", LectureContentType.QUIZ, False, 240, None, None),
                        ],
                    },
                ],
            },
            {
                "instructor_id": inst2_id,
                "category_slug": "python-ai-llms",
                "title": "Python AI & LLM Engineering Bootcamp",
                "slug": "python-ai-llm-engineering",
                "subtitle": "Build production AI agents, RAG pipelines, embeddings, and FastAPI inference backends in Python.",
                "description": "From Python async fundamentals to vector databases, semantic chunking, tool-calling agents, and evaluation harnesses.",
                "price": Decimal("59.99"),
                "level": CourseLevel.BEG,
                "avg_rating": 4.8,
                "total_students": 2790,
                "thumbnail_url": "http://localhost:9000/thumbnails/python-ai.jpg",
                "sections": [
                    {
                        "title": "Foundations of Modern LLM Applications",
                        "lectures": [
                            ("Tokenization, Context Windows & Structured Outputs", LectureContentType.VID, True, 480, "http://localhost:9000/hls-streams/python-ai/lec1/master.m3u8", None),
                            ("Building Retrieval-Augmented Generation (RAG)", LectureContentType.VID, False, 960, "http://localhost:9000/hls-streams/python-ai/lec2/master.m3u8", None),
                        ],
                    },
                    {
                        "title": "Evaluating & Serving AI Pipelines",
                        "lectures": [
                            ("Async FastAPI Streaming Responses", LectureContentType.VID, False, 640, "http://localhost:9000/hls-streams/python-ai/lec3/master.m3u8", None),
                            ("Prompt & Retrieval Evaluation Checklist", LectureContentType.ART, False, 300, None, "# Evaluating RAG\n\nMeasure faithfulness, context precision, and latency percentiles."),
                        ],
                    },
                ],
            },
            {
                "instructor_id": inst1_id,
                "category_slug": "kubernetes-orchestration",
                "title": "Docker & Kubernetes: Production Container Platforms",
                "slug": "docker-kubernetes-production",
                "subtitle": "Containerize microservices with multi-stage Dockerfiles and orchestrate deployments on Kubernetes.",
                "description": "Deep dive into Linux namespaces, multi-stage builds, Kubernetes Pods, Services, Ingress, HPA, and Helm.",
                "price": Decimal("54.99"),
                "level": CourseLevel.INT,
                "avg_rating": 4.6,
                "total_students": 1950,
                "thumbnail_url": "http://localhost:9000/thumbnails/docker-k8s.jpg",
                "sections": [
                    {
                        "title": "Multi-Stage Docker Builds & Image Hardening",
                        "lectures": [
                            ("Layer Caching & Distroless Runtime Images", LectureContentType.VID, True, 410, "http://localhost:9000/hls-streams/docker-k8s/lec1/master.m3u8", None),
                            ("Docker Compose Healthchecks & Networking", LectureContentType.VID, False, 620, "http://localhost:9000/hls-streams/docker-k8s/lec2/master.m3u8", None),
                        ],
                    },
                    {
                        "title": "Kubernetes Workloads & Autoscaling",
                        "lectures": [
                            ("Deployments, Readiness Probes & Rolling Updates", LectureContentType.VID, False, 880, "http://localhost:9000/hls-streams/docker-k8s/lec3/master.m3u8", None),
                            ("Kubernetes Scheduling Quiz", LectureContentType.QUIZ, False, 180, None, None),
                        ],
                    },
                ],
            },
            {
                "instructor_id": inst1_id,
                "category_slug": "system-design",
                "title": "Grokking Large-Scale System Design & Distributed Caching",
                "slug": "system-design-distributed-caching",
                "subtitle": "Architect million-user video streaming, e-commerce checkouts, rate limiters, and sharded databases.",
                "description": "Master load balancing, consistent hashing, Redis cache-aside vs write-through, database partitioning, and HLS CDN delivery.",
                "price": Decimal("94.99"),
                "level": CourseLevel.ADV,
                "avg_rating": 4.9,
                "total_students": 2680,
                "thumbnail_url": "http://localhost:9000/thumbnails/system-design.jpg",
                "sections": [
                    {
                        "title": "Scaling Reads, Caching & Consistent Hashing",
                        "lectures": [
                            ("Back-of-the-Envelope Capacity Estimation", LectureContentType.VID, True, 450, "http://localhost:9000/hls-streams/sysdesign/lec1/master.m3u8", None),
                            ("Cache Stampede Prevention & Redis Cluster", LectureContentType.VID, False, 890, "http://localhost:9000/hls-streams/sysdesign/lec2/master.m3u8", None),
                        ],
                    },
                    {
                        "title": "Case Study: Udemy-Scale Video LMS",
                        "lectures": [
                            ("Async FFmpeg HLS Transcoding Pipeline", LectureContentType.VID, False, 940, "http://localhost:9000/hls-streams/sysdesign/lec3/master.m3u8", None),
                            ("Idempotent Checkout & Revenue Split Architecture", LectureContentType.ART, False, 400, None, "# Idempotent Payment Processing\n\nUse Idempotency-Key locks and webhook signature verification to avoid double charges."),
                        ],
                    },
                ],
            },
        ]

        for cdef in courses_data:
            course = Course(
                instructor_id=cdef["instructor_id"],
                category_id=slug_to_cat[cdef["category_slug"]].id,
                title=cdef["title"],
                slug=cdef["slug"],
                subtitle=cdef["subtitle"],
                description=cdef["description"],
                language="English",
                price=cdef["price"],
                level=cdef["level"],
                status=CourseStatus.PUB,
                thumbnail_url=cdef["thumbnail_url"],
                avg_rating=cdef["avg_rating"],
                total_students=cdef["total_students"],
            )
            session.add(course)
            await session.flush()

            for sec_idx, sec_def in enumerate(cdef["sections"], start=1):
                section = Section(
                    course_id=course.id,
                    title=sec_def["title"],
                    sort_order=sec_idx,
                )
                session.add(section)
                await session.flush()

                for lec_idx, lec_tuple in enumerate(sec_def["lectures"], start=1):
                    title, ctype, preview, duration, hls_url, article = lec_tuple
                    lecture = Lecture(
                        section_id=section.id,
                        title=title,
                        content_type=ctype,
                        article_content=article,
                        media_id=uuid.uuid4() if ctype == LectureContentType.VID else None,
                        video_hls_url=hls_url,
                        duration_sec=duration,
                        is_free_preview=preview,
                        sort_order=lec_idx,
                    )
                    session.add(lecture)

        await session.commit()
        print("[seed] Seeded 5 parent categories, 10 subcategories, and 6 published courses into catalog_db.")


async def main() -> None:
    try:
        await seed()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
