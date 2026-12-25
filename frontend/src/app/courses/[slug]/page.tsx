"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  Award,
  CheckCircle2,
  Clock,
  FileText,
  Globe,
  HelpCircle,
  Lock,
  PlayCircle,
  ShieldCheck,
  Star,
} from "lucide-react";
import { CourseThumbnail } from "@/components/CourseThumbnail";
import { HlsPlayer } from "@/components/HlsPlayer";
import { AccordionItem } from "@/components/ui/accordion";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { useAuth } from "@/contexts/AuthContext";
import { useCart } from "@/contexts/CartContext";
import { apiRequest } from "@/lib/api";
import type { CourseDetail, Lecture, PaginatedReviews } from "@/lib/types";
import { formatDuration, formatPrice, levelLabel } from "@/lib/utils";

export default function CourseDetailPage() {
  const params = useParams<{ slug: string }>();
  const slug = params?.slug ?? "";
  const router = useRouter();
  const { user } = useAuth();
  const { addToCart, cart } = useCart();

  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [reviews, setReviews] = useState<PaginatedReviews | null>(null);
  const [enrolled, setEnrolled] = useState(false);
  const [loading, setLoading] = useState(true);
  const [previewLecture, setPreviewLecture] = useState<Lecture | null>(null);
  const [previewStreamUrl, setPreviewStreamUrl] = useState<string | null>(null);
  const [cartMsg, setCartMsg] = useState<string | null>(null);
  const [busyCart, setBusyCart] = useState(false);

  useEffect(() => {
    if (!slug) return;
    setLoading(true);
    apiRequest<CourseDetail>(`/courses/${encodeURIComponent(slug)}`, {
      skipAuth: true,
    })
      .then(async (detail) => {
        setCourse(detail);
        try {
          const rev = await apiRequest<PaginatedReviews>(
            `/courses/${detail.id}/reviews?limit=10`,
            { skipAuth: true }
          );
          setReviews(rev);
        } catch {
          // ignore
        }
        if (user) {
          try {
            const enrs = await apiRequest<{ course_id: string }[]>("/enrollments/me");
            setEnrolled(enrs.some((e) => e.course_id === detail.id));
          } catch {
            // ignore
          }
        }
      })
      .catch(() => setCourse(null))
      .finally(() => setLoading(false));
  }, [slug, user]);

  useEffect(() => {
    setPreviewStreamUrl(null);
    if (!previewLecture?.media_id) return;
    let cancelled = false;
    apiRequest<{ stream_url: string }>(
      `/media/${previewLecture.media_id}/stream-url`,
      { skipAuth: true }
    )
      .then((res) => {
        if (!cancelled) setPreviewStreamUrl(res.stream_url);
      })
      .catch(() => {
        // no stream yet: the player shows its "not available" message
      });
    return () => {
      cancelled = true;
    };
  }, [previewLecture]);

  if (loading) {
    return (
      <div className="udemy-container py-16 text-sm text-[var(--udemy-muted)]">
        Loading course details...
      </div>
    );
  }

  if (!course) {
    return (
      <div className="udemy-container py-20 text-center">
        <h1 className="text-2xl font-bold">Course not found</h1>
        <Link href="/courses" className="mt-4 inline-block">
          <Button variant="outline">Back to catalog</Button>
        </Link>
      </div>
    );
  }

  const inCart = cart.items.some((item) => item.course_id === course.id);

  const handleAddToCart = async () => {
    setBusyCart(true);
    setCartMsg(null);
    try {
      await addToCart(course.id);
      setCartMsg("Added to cart!");
    } catch (err) {
      setCartMsg((err as Error).message);
    } finally {
      setBusyCart(false);
    }
  };

  const handleBuyNow = async () => {
    setBusyCart(true);
    setCartMsg(null);
    try {
      if (!inCart) {
        await addToCart(course.id);
      }
      router.push(user ? "/checkout" : "/login");
    } catch (err) {
      setCartMsg((err as Error).message);
    } finally {
      setBusyCart(false);
    }
  };

  return (
    <div>
      {/* Dark Hero Banner */}
      <section className="bg-[var(--udemy-black)] text-white">
        <div className="udemy-container grid gap-10 py-10 lg:grid-cols-12">
          <div className="lg:col-span-8">
            <div className="flex flex-wrap items-center gap-2 text-xs font-bold text-[#C0C4FC]">
              <Link href="/courses" className="hover:underline">
                Courses
              </Link>
              <span>›</span>
              <Link
                href={`/courses?category=${course.category.slug}`}
                className="hover:underline"
              >
                {course.category.name}
              </Link>
            </div>

            <h1 className="mt-3 text-2xl font-extrabold leading-tight sm:text-4xl">
              {course.title}
            </h1>
            <p className="mt-3 text-base text-neutral-200 sm:text-lg">
              {course.subtitle}
            </p>

            <div className="mt-4 flex flex-wrap items-center gap-3 text-sm">
              <Badge variant="bestseller">Bestseller</Badge>
              <span className="flex items-center gap-1 font-bold text-[#F3CA8C]">
                {course.avg_rating.toFixed(1)}
                <Star className="h-4 w-4 fill-[#F3CA8C]" />
              </span>
              <span className="text-neutral-300">
                ({course.total_students.toLocaleString()} students)
              </span>
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-5 text-xs text-neutral-300">
              <span>
                Created by{" "}
                <strong className="text-white">{course.instructor.full_name}</strong>
              </span>
              <span className="flex items-center gap-1">
                <Globe className="h-3.5 w-3.5" /> {course.language}
              </span>
              <span>Level: {levelLabel(course.level)}</span>
            </div>
          </div>

          {/* Sticky Purchase Card */}
          <div className="lg:col-span-4">
            <div className="border border-[var(--udemy-border)] bg-white text-[var(--udemy-black)] shadow-xl lg:sticky lg:top-24">
              <CourseThumbnail
                src={course.thumbnail_url}
                title={course.title}
                className="aspect-video w-full border-b border-[var(--udemy-border)]"
              />
              <div className="p-6">
                <div className="text-3xl font-extrabold">
                  {formatPrice(course.price)}
                </div>

                {enrolled ? (
                  <Link href={`/learn/${course.id}`} className="mt-4 block">
                    <Button size="lg" className="w-full">
                      Go to course player
                    </Button>
                  </Link>
                ) : (
                  <div className="mt-4 space-y-2.5">
                    <Button
                      size="lg"
                      className="w-full"
                      disabled={busyCart || inCart}
                      onClick={() => void handleAddToCart()}
                    >
                      {inCart ? "In Cart" : busyCart ? "Adding..." : "Add to cart"}
                    </Button>
                    <Button
                      size="lg"
                      variant="outline"
                      className="w-full"
                      disabled={busyCart}
                      onClick={() => void handleBuyNow()}
                    >
                      Buy now
                    </Button>
                  </div>
                )}

                {cartMsg ? (
                  <p className="mt-2 text-center text-xs font-bold text-[var(--udemy-purple-deep)]">
                    {cartMsg}
                  </p>
                ) : null}

                <p className="mt-3 flex items-center justify-center gap-1.5 text-xs text-[var(--udemy-muted)]">
                  <ShieldCheck className="h-4 w-4" />
                  30-Day Money-Back Guarantee
                </p>

                <div className="mt-5 space-y-2 border-t border-[var(--udemy-border)] pt-4 text-xs text-[var(--udemy-black)]">
                  <p className="font-bold">This course includes:</p>
                  <p className="flex items-center gap-2">
                    <Clock className="h-4 w-4 text-[var(--udemy-muted)]" />
                    {formatDuration(course.total_duration_sec)} on-demand content
                  </p>
                  <p className="flex items-center gap-2">
                    <PlayCircle className="h-4 w-4 text-[var(--udemy-muted)]" />
                    {course.total_lectures} lectures across {course.sections.length} sections
                  </p>
                  <p className="flex items-center gap-2">
                    <Award className="h-4 w-4 text-[var(--udemy-muted)]" />
                    Verified PDF Certificate of Completion
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Main Content Body */}
      <section className="udemy-container py-10 lg:grid lg:grid-cols-12 lg:gap-10">
        <div className="space-y-10 lg:col-span-8">
          {/* Description */}
          <div className="border border-[var(--udemy-border)] bg-white p-6">
            <h2 className="text-xl font-bold">Course Description</h2>
            <p className="mt-3 whitespace-pre-line text-sm leading-relaxed text-[var(--udemy-black)]">
              {course.description || course.subtitle}
            </p>
          </div>

          {/* Curriculum Accordion */}
          <div>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-xl font-bold">Course content</h2>
              <span className="text-xs text-[var(--udemy-muted)]">
                {course.sections.length} sections • {course.total_lectures} lectures •{" "}
                {formatDuration(course.total_duration_sec)}
              </span>
            </div>

            <div className="border border-[var(--udemy-border)]">
              {course.sections.map((sec, idx) => (
                <AccordionItem
                  key={sec.id}
                  title={sec.title}
                  subtitle={`${sec.lectures.length} lectures`}
                  defaultOpen={idx === 0}
                >
                  <ul className="divide-y divide-[var(--udemy-border)]">
                    {sec.lectures.map((lec) => (
                      <li
                        key={lec.id}
                        className="flex items-center justify-between gap-4 px-4 py-3 text-sm"
                      >
                        <div className="flex items-center gap-3">
                          {lec.content_type === "VID" ? (
                            <PlayCircle className="h-4 w-4 shrink-0 text-[var(--udemy-black)]" />
                          ) : lec.content_type === "QUIZ" ? (
                            <HelpCircle className="h-4 w-4 shrink-0 text-[var(--udemy-purple)]" />
                          ) : (
                            <FileText className="h-4 w-4 shrink-0 text-[var(--udemy-muted)]" />
                          )}
                          <span>{lec.title}</span>
                        </div>

                        <div className="flex items-center gap-3 text-xs">
                          {lec.is_free_preview ? (
                            <button
                              type="button"
                              onClick={() => setPreviewLecture(lec)}
                              className="font-bold text-[var(--udemy-purple-deep)] underline"
                            >
                              Preview
                            </button>
                          ) : (
                            <Lock className="h-3.5 w-3.5 text-[var(--udemy-muted)]" />
                          )}
                          <span className="font-mono text-[var(--udemy-muted)]">
                            {formatDuration(lec.duration_sec)}
                          </span>
                        </div>
                      </li>
                    ))}
                  </ul>
                </AccordionItem>
              ))}
            </div>
          </div>

          {/* Instructor Bio */}
          <div className="border border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-6">
            <h2 className="text-xl font-bold">Instructor</h2>
            <div className="mt-4 flex items-start gap-4">
              <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-full bg-[var(--udemy-black)] text-xl font-extrabold text-white">
                {course.instructor.full_name.slice(0, 1).toUpperCase()}
              </div>
              <div>
                <h3 className="text-lg font-bold text-[var(--udemy-purple-deep)]">
                  {course.instructor.full_name}
                </h3>
                {course.instructor.headline ? (
                  <p className="text-sm text-[var(--udemy-muted)]">
                    {course.instructor.headline}
                  </p>
                ) : null}
                <p className="mt-2 flex items-center gap-2 text-xs text-[var(--udemy-black)]">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  Verified Platform Instructor
                </p>
              </div>
            </div>
          </div>

          {/* 1-5 Star Review Histogram & Student Reviews */}
          <div>
            <h2 className="text-xl font-bold">Student feedback</h2>
            <div className="mt-4 grid gap-6 border border-[var(--udemy-border)] bg-white p-6 sm:grid-cols-12">
              <div className="flex flex-col items-center justify-center sm:col-span-4">
                <span className="text-5xl font-extrabold text-[var(--udemy-rating)]">
                  {(reviews?.total_reviews ? reviews.avg_rating : course.avg_rating).toFixed(1)}
                </span>
                <div className="mt-2 flex text-[var(--udemy-rating)]">
                  {Array.from({ length: 5 }).map((_, i) => (
                    <Star key={i} className="h-4 w-4 fill-[var(--udemy-rating)]" />
                  ))}
                </div>
                <span className="mt-1 text-xs font-bold text-[var(--udemy-rating)]">
                  {reviews?.total_reviews ?? 0} verified reviews
                </span>
              </div>

              <div className="space-y-2 sm:col-span-8">
                {["5", "4", "3", "2", "1"].map((star) => {
                  const count = reviews?.histogram?.[star] ?? 0;
                  const pct =
                    reviews && reviews.total_reviews > 0
                      ? Math.round((count / reviews.total_reviews) * 100)
                      : 0;
                  return (
                    <div key={star} className="flex items-center gap-3 text-xs">
                      <span className="w-10 font-bold">{star} star</span>
                      <div className="h-2.5 flex-1 bg-[var(--udemy-border)]">
                        <div
                          className="h-full bg-[var(--udemy-muted)]"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                      <span className="w-10 text-right font-mono text-[var(--udemy-muted)]">
                        {pct}%
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            {reviews && reviews.items.length > 0 ? (
              <div className="mt-4 space-y-4">
                {reviews.items.map((rev) => (
                  <div
                    key={rev.id}
                    className="border border-[var(--udemy-border)] bg-white p-4"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-bold">{rev.user_name}</span>
                      <span className="flex items-center gap-1 text-xs font-bold text-[var(--udemy-rating)]">
                        {rev.rating} <Star className="h-3.5 w-3.5 fill-[var(--udemy-rating)]" />
                      </span>
                    </div>
                    <p className="mt-2 text-sm text-[var(--udemy-black)]">
                      {rev.comment}
                    </p>
                  </div>
                ))}
              </div>
            ) : null}
          </div>
        </div>
      </section>

      {/* Free Preview Modal */}
      <Dialog
        open={previewLecture !== null}
        onClose={() => setPreviewLecture(null)}
        title={previewLecture ? `Course Preview: ${previewLecture.title}` : "Preview"}
      >
        {previewLecture ? (
          previewLecture.content_type === "VID" ? (
            <HlsPlayer
              key={previewLecture.id}
              src={previewStreamUrl}
              title={previewLecture.title}
            />
          ) : (
            <div className="whitespace-pre-line bg-[var(--udemy-surface)] p-4 text-sm">
              {previewLecture.article_content ?? "Free preview article content."}
            </div>
          )
        ) : null}
      </Dialog>
    </div>
  );
}
