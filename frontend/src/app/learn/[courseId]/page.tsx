"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  Award,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  FileText,
  HelpCircle,
  MessageSquare,
  PanelRightClose,
  PanelRightOpen,
  PlayCircle,
  Star,
} from "lucide-react";
import { HlsPlayer } from "@/components/HlsPlayer";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs } from "@/components/ui/tabs";
import { useAuth } from "@/contexts/AuthContext";
import { ApiError, apiRequest } from "@/lib/api";
import type {
  CourseLearnResponse,
  LearnLectureItem,
  ProgressUpdateResponse,
  QAThreadNode,
  QuizSubmitResponse,
  ReviewItem,
} from "@/lib/types";
import { formatDuration } from "@/lib/utils";

export default function LearnCoursePage() {
  const params = useParams<{ courseId: string }>();
  const courseId = params?.courseId ?? "";
  const { user } = useAuth();

  const [data, setData] = useState<CourseLearnResponse | null>(null);
  const [activeLectureId, setActiveLectureId] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(true);
  const [theaterMode, setTheaterMode] = useState(false);
  const [autoComplete, setAutoComplete] = useState(true);
  const [bottomTab, setBottomTab] = useState("overview");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  // Quiz state
  const [quizAnswers, setQuizAnswers] = useState<Record<string, number>>({});
  const [quizResult, setQuizResult] = useState<QuizSubmitResponse | null>(null);
  const [submittingQuiz, setSubmittingQuiz] = useState(false);

  // Q&A state
  const [qaTree, setQaTree] = useState<QAThreadNode[]>([]);
  const [questionText, setQuestionText] = useState("");
  const [replyTexts, setReplyTexts] = useState<Record<string, string>>({});

  // Review state
  const [reviewRating, setReviewRating] = useState(5);
  const [reviewComment, setReviewComment] = useState("");
  const [reviewSaved, setReviewSaved] = useState<string | null>(null);

  const loadLearn = useCallback(async () => {
    if (!courseId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiRequest<CourseLearnResponse>(`/courses/${courseId}/learn`);
      setData(res);
      const flat = res.sections.flatMap((s) => s.lectures);
      if (flat.length > 0) {
        setActiveLectureId((prev) => prev ?? flat[0].id);
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.detail
          : "Unable to load course player. Confirm you are enrolled."
      );
    } finally {
      setLoading(false);
    }
  }, [courseId]);

  useEffect(() => {
    if (user) {
      void loadLearn();
    } else {
      setLoading(false);
    }
  }, [user, loadLearn]);

  const flatLectures = useMemo(
    () => (data ? data.sections.flatMap((s) => s.lectures) : []),
    [data]
  );

  const activeLecture: LearnLectureItem | null = useMemo(() => {
    if (!flatLectures.length) return null;
    return flatLectures.find((l) => l.id === activeLectureId) ?? flatLectures[0];
  }, [flatLectures, activeLectureId]);

  useEffect(() => {
    setQuizAnswers({});
    setQuizResult(null);
    if (!activeLecture) return;
    apiRequest<QAThreadNode[]>(`/lectures/${activeLecture.id}/qa`, { skipAuth: true })
      .then(setQaTree)
      .catch(() => setQaTree([]));
  }, [activeLecture]);

  const saveProgress = useCallback(
    async (lectureId: string, watchedSeconds: number, isCompleted: boolean) => {
      if (!data) return;
      try {
        const res = await apiRequest<ProgressUpdateResponse>(
          `/enrollments/${data.enrollment_id}/lectures/${lectureId}/progress`,
          {
            method: "PUT",
            body: JSON.stringify({
              watched_seconds: watchedSeconds,
              is_completed: isCompleted,
            }),
          }
        );
        setData((prev) => {
          if (!prev) return prev;
          return {
            ...prev,
            progress_pct: res.progress_pct,
            completed_at: res.completed_at,
            certificate: res.certificate ?? prev.certificate,
            sections: prev.sections.map((sec) => ({
              ...sec,
              lectures: sec.lectures.map((lec) =>
                lec.id === lectureId
                  ? {
                      ...lec,
                      watched_seconds: res.watched_seconds,
                      is_completed: res.is_completed,
                    }
                  : lec
              ),
            })),
          };
        });
      } catch {
        // ignore transient heartbeat failure
      }
    },
    [data]
  );

  const handleQuizSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeLecture?.quiz) return;
    setSubmittingQuiz(true);
    try {
      const res = await apiRequest<QuizSubmitResponse>(
        `/lectures/${activeLecture.id}/quiz/submit`,
        {
          method: "POST",
          body: JSON.stringify({ answers: quizAnswers }),
        }
      );
      setQuizResult(res);
      if (res.passed) {
        setData((prev) =>
          prev
            ? {
                ...prev,
                progress_pct: res.progress_pct,
                certificate: res.certificate ?? prev.certificate,
                sections: prev.sections.map((sec) => ({
                  ...sec,
                  lectures: sec.lectures.map((lec) =>
                    lec.id === activeLecture.id
                      ? { ...lec, is_completed: true }
                      : lec
                  ),
                })),
              }
            : prev
        );
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Quiz submission failed.");
    } finally {
      setSubmittingQuiz(false);
    }
  };

  const handleAskQuestion = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeLecture || !questionText.trim()) return;
    const created = await apiRequest<QAThreadNode>(
      `/lectures/${activeLecture.id}/qa`,
      {
        method: "POST",
        body: JSON.stringify({ body: questionText.trim() }),
      }
    );
    setQaTree((prev) => [...prev, created]);
    setQuestionText("");
  };

  const handleReply = async (parentId: string) => {
    if (!activeLecture) return;
    const text = (replyTexts[parentId] ?? "").trim();
    if (!text) return;
    const reply = await apiRequest<QAThreadNode>(
      `/lectures/${activeLecture.id}/qa`,
      {
        method: "POST",
        body: JSON.stringify({ body: text, parent_id: parentId }),
      }
    );
    setQaTree((prev) =>
      prev.map((q) =>
        q.id === parentId ? { ...q, replies: [...q.replies, reply] } : q
      )
    );
    setReplyTexts((prev) => ({ ...prev, [parentId]: "" }));
  };

  const handleSubmitReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!data) return;
    setReviewSaved(null);
    await apiRequest<ReviewItem>(`/courses/${data.course_id}/reviews`, {
      method: "POST",
      body: JSON.stringify({ rating: reviewRating, comment: reviewComment }),
    });
    setReviewSaved("Your review was saved and published!");
  };

  if (!user) {
    return (
      <div className="udemy-container py-20 text-center">
        <h1 className="text-2xl font-bold">Please sign in to access the classroom</h1>
        <Link href="/login" className="mt-4 inline-block">
          <Button>Log in</Button>
        </Link>
      </div>
    );
  }

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#1C1D1F] text-white">
        Loading classroom...
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="udemy-container py-20 text-center">
        <h1 className="text-2xl font-bold text-red-600">Access Denied</h1>
        <p className="mt-2 text-sm text-[var(--udemy-muted)]">
          {error ?? "Enrollment not found."}
        </p>
        <Link href="/my-learning" className="mt-5 inline-block">
          <Button variant="outline">Back to My Learning</Button>
        </Link>
      </div>
    );
  }

  const pct = Math.round(data.progress_pct);
  const ringRadius = 14;
  const ringCircumference = 2 * Math.PI * ringRadius;
  const ringOffset = ringCircumference - (pct / 100) * ringCircumference;

  return (
    <div className="flex min-h-screen flex-col bg-white">
      {/* Distraction-free #1C1D1F Top Classroom Bar */}
      <header className="flex h-14 items-center justify-between border-b border-[#3E4143] bg-[var(--udemy-black)] px-4 text-white">
        <div className="flex items-center gap-4">
          <Link
            href="/my-learning"
            className="flex items-center gap-1 text-xs font-bold text-neutral-300 hover:text-white"
          >
            <ChevronLeft className="h-4 w-4" /> My Learning
          </Link>
          <span className="hidden h-4 w-px bg-[#3E4143] sm:inline-block" />
          <h1 className="max-w-[260px] truncate text-sm font-bold sm:max-w-lg">
            {data.course_title}
          </h1>
        </div>

        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2 text-xs font-bold">
            <svg className="h-9 w-9 -rotate-90" viewBox="0 0 36 36">
              <circle
                cx="18"
                cy="18"
                r={ringRadius}
                fill="none"
                stroke="#3E4143"
                strokeWidth="3"
              />
              <circle
                cx="18"
                cy="18"
                r={ringRadius}
                fill="none"
                stroke="#A435F0"
                strokeWidth="3"
                strokeDasharray={ringCircumference}
                strokeDashoffset={ringOffset}
                strokeLinecap="round"
              />
            </svg>
            <span>{pct}% complete</span>
          </div>

          {data.certificate ? (
            <Link href={`/certificates/${data.certificate.verification_code}`}>
              <Button size="sm" variant="default">
                <Award className="mr-1.5 h-3.5 w-3.5" /> Certificate
              </Button>
            </Link>
          ) : null}

          <button
            type="button"
            onClick={() => setDrawerOpen((v) => !v)}
            className="flex items-center gap-1.5 border border-[#3E4143] px-2.5 py-1.5 text-xs font-bold text-neutral-200 hover:text-white"
          >
            {drawerOpen ? (
              <>
                <PanelRightClose className="h-4 w-4" /> Hide curriculum
              </>
            ) : (
              <>
                <PanelRightOpen className="h-4 w-4" /> Course content
              </>
            )}
          </button>
        </div>
      </header>

      {/* Main Split Workspace */}
      <div className="flex flex-1 flex-col lg:flex-row">
        {/* Left Player + Bottom Tabs */}
        <div className="flex-1 overflow-y-auto">
          {activeLecture ? (
            <>
              {activeLecture.content_type === "VID" ? (
                <HlsPlayer
                  key={activeLecture.id}
                  src={activeLecture.stream_url}
                  title={activeLecture.title}
                  initialPosition={activeLecture.watched_seconds}
                  theaterMode={theaterMode}
                  onToggleTheater={() => setTheaterMode((v) => !v)}
                  onHeartbeat={(secs) =>
                    void saveProgress(activeLecture.id, secs, activeLecture.is_completed)
                  }
                  onEnded={() =>
                    void saveProgress(
                      activeLecture.id,
                      activeLecture.duration_sec || activeLecture.watched_seconds,
                      autoComplete || activeLecture.is_completed
                    )
                  }
                />
              ) : activeLecture.content_type === "ART" ? (
                <div className="border-b border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-8">
                  <div className="mx-auto max-w-3xl border border-[var(--udemy-border)] bg-white p-6">
                    <Badge variant="purple" className="mb-3">
                      Article Lecture
                    </Badge>
                    <h2 className="text-2xl font-bold">{activeLecture.title}</h2>
                    <div className="mt-4 whitespace-pre-line text-sm leading-relaxed text-[var(--udemy-black)]">
                      {activeLecture.article_content ?? "No article body provided."}
                    </div>
                  </div>
                </div>
              ) : (
                <div className="border-b border-[var(--udemy-border)] bg-[var(--udemy-black)] p-8 text-white">
                  <div className="mx-auto flex max-w-3xl items-center justify-between">
                    <div>
                      <Badge variant="bestseller" className="mb-2">
                        Interactive Quiz
                      </Badge>
                      <h2 className="text-2xl font-bold">{activeLecture.title}</h2>
                    </div>
                    <Button onClick={() => setBottomTab("quiz")}>
                      Open Quiz Runner <ChevronRight className="ml-1 h-4 w-4" />
                    </Button>
                  </div>
                </div>
              )}

              {/* Quick Completion Bar */}
              <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--udemy-border)] bg-[var(--udemy-surface)] px-6 py-3 text-xs">
                <div className="flex items-center gap-4">
                  <label className="flex cursor-pointer items-center gap-2 font-bold">
                    <input
                      type="checkbox"
                      checked={autoComplete}
                      onChange={(e) => setAutoComplete(e.target.checked)}
                    />
                    Auto-complete on video end
                  </label>
                </div>
                <Button
                  size="sm"
                  variant={activeLecture.is_completed ? "outline" : "default"}
                  onClick={() =>
                    void saveProgress(
                      activeLecture.id,
                      activeLecture.watched_seconds,
                      !activeLecture.is_completed
                    )
                  }
                >
                  <CheckCircle2 className="mr-1.5 h-3.5 w-3.5" />
                  {activeLecture.is_completed ? "Completed" : "Mark as complete"}
                </Button>
              </div>

              {/* Bottom Tabs */}
              <div className="mx-auto max-w-5xl p-6">
                <Tabs
                  active={bottomTab}
                  onChange={setBottomTab}
                  tabs={[
                    { key: "overview", label: "Overview" },
                    { key: "qa", label: `Q&A (${qaTree.length})` },
                    ...(activeLecture.quiz
                      ? [{ key: "quiz", label: "Quiz" }]
                      : []),
                    { key: "review", label: "Leave a Review" },
                  ]}
                />

                <div className="mt-6">
                  {bottomTab === "overview" ? (
                    <div className="space-y-3">
                      <h3 className="text-lg font-bold">{activeLecture.title}</h3>
                      <p className="text-sm text-[var(--udemy-muted)]">
                        Course: {data.course_title} • Progress: {data.progress_pct}%
                      </p>
                      {data.certificate ? (
                        <div className="border border-emerald-300 bg-emerald-50 p-4 text-sm text-emerald-900">
                          Course completed! Certificate code:{" "}
                          <Link
                            href={`/certificates/${data.certificate.verification_code}`}
                            className="font-mono font-bold underline"
                          >
                            {data.certificate.verification_code}
                          </Link>
                        </div>
                      ) : null}
                    </div>
                  ) : null}

                  {bottomTab === "qa" ? (
                    <div className="space-y-6">
                      <form onSubmit={handleAskQuestion} className="flex gap-2">
                        <Input
                          value={questionText}
                          onChange={(e) => setQuestionText(e.target.value)}
                          placeholder="Ask a question about this lecture..."
                        />
                        <Button type="submit">Ask</Button>
                      </form>

                      <div className="space-y-4">
                        {qaTree.length === 0 ? (
                          <p className="text-sm text-[var(--udemy-muted)]">
                            No questions yet. Start the discussion!
                          </p>
                        ) : (
                          qaTree.map((q) => (
                            <div
                              key={q.id}
                              className="border border-[var(--udemy-border)] bg-white p-4"
                            >
                              <div className="flex items-center justify-between text-xs text-[var(--udemy-muted)]">
                                <span className="font-bold text-[var(--udemy-black)]">
                                  {q.user_name}
                                </span>
                                <span>
                                  {new Date(q.created_at).toLocaleDateString()}
                                </span>
                              </div>
                              <p className="mt-2 text-sm">{q.body}</p>

                              {q.replies.length > 0 ? (
                                <div className="mt-3 space-y-2 border-l-2 border-[var(--udemy-purple)] pl-4">
                                  {q.replies.map((r) => (
                                    <div key={r.id} className="bg-[var(--udemy-surface)] p-2.5">
                                      <p className="text-xs font-bold">{r.user_name}</p>
                                      <p className="mt-1 text-sm">{r.body}</p>
                                    </div>
                                  ))}
                                </div>
                              ) : null}

                              <div className="mt-3 flex gap-2">
                                <Input
                                  value={replyTexts[q.id] ?? ""}
                                  onChange={(e) =>
                                    setReplyTexts((prev) => ({
                                      ...prev,
                                      [q.id]: e.target.value,
                                    }))
                                  }
                                  placeholder="Write a reply..."
                                  className="h-9 text-xs"
                                />
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="outline"
                                  onClick={() => void handleReply(q.id)}
                                >
                                  <MessageSquare className="mr-1 h-3.5 w-3.5" /> Reply
                                </Button>
                              </div>
                            </div>
                          ))
                        )}
                      </div>
                    </div>
                  ) : null}

                  {bottomTab === "quiz" && activeLecture.quiz ? (
                    <form onSubmit={handleQuizSubmit} className="space-y-6">
                      <div className="flex items-center justify-between border border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-4">
                        <span className="text-sm font-bold">
                          Passing score: {activeLecture.quiz.passing_score}%
                        </span>
                        {quizResult ? (
                          <Badge variant={quizResult.passed ? "success" : "warning"}>
                            Score: {quizResult.score}% (
                            {quizResult.passed ? "PASSED" : "TRY AGAIN"})
                          </Badge>
                        ) : null}
                      </div>

                      {activeLecture.quiz.questions.map((q, idx) => (
                        <div
                          key={q.id}
                          className="border border-[var(--udemy-border)] p-4"
                        >
                          <p className="font-bold">
                            {idx + 1}. {q.question}
                          </p>
                          <div className="mt-3 space-y-2">
                            {q.options.map((opt, optIdx) => (
                              <label
                                key={optIdx}
                                className="flex cursor-pointer items-center gap-2.5 text-sm"
                              >
                                <input
                                  type="radio"
                                  name={`quiz_${q.id}`}
                                  checked={quizAnswers[q.id] === optIdx}
                                  onChange={() =>
                                    setQuizAnswers((prev) => ({
                                      ...prev,
                                      [q.id]: optIdx,
                                    }))
                                  }
                                />
                                <span>{opt}</span>
                              </label>
                            ))}
                          </div>
                        </div>
                      ))}

                      <Button type="submit" disabled={submittingQuiz}>
                        {submittingQuiz ? "Grading..." : "Submit Quiz"}
                      </Button>
                    </form>
                  ) : null}

                  {bottomTab === "review" ? (
                    <form onSubmit={handleSubmitReview} className="max-w-lg space-y-4">
                      <div>
                        <label className="mb-1.5 block text-xs font-bold uppercase">
                          Rating (1–5 Stars)
                        </label>
                        <div className="flex gap-2">
                          {[1, 2, 3, 4, 5].map((num) => (
                            <button
                              key={num}
                              type="button"
                              onClick={() => setReviewRating(num)}
                              className="p-1"
                            >
                              <Star
                                className={`h-6 w-6 ${
                                  num <= reviewRating
                                    ? "fill-[var(--udemy-rating)] text-[var(--udemy-rating)]"
                                    : "text-neutral-300"
                                }`}
                              />
                            </button>
                          ))}
                        </div>
                      </div>

                      <div>
                        <label className="mb-1.5 block text-xs font-bold uppercase">
                          Review Comment
                        </label>
                        <textarea
                          rows={4}
                          value={reviewComment}
                          onChange={(e) => setReviewComment(e.target.value)}
                          placeholder="Share your experience with this course..."
                          className="w-full border border-[var(--udemy-black)] p-3 text-sm"
                        />
                      </div>

                      <Button type="submit">Submit Review</Button>
                      {reviewSaved ? (
                        <p className="text-sm font-bold text-emerald-700">
                          {reviewSaved}
                        </p>
                      ) : null}
                    </form>
                  ) : null}
                </div>
              </div>
            </>
          ) : null}
        </div>

        {/* Collapsible Right Curriculum Drawer */}
        {drawerOpen ? (
          <aside className="w-full border-t border-[var(--udemy-border)] bg-[var(--udemy-surface)] lg:w-96 lg:border-l lg:border-t-0">
            <div className="border-b border-[var(--udemy-border)] bg-white px-4 py-3 font-bold">
              Course content
            </div>
            <div className="max-h-[calc(100vh-7rem)] overflow-y-auto">
              {data.sections.map((sec) => (
                <div key={sec.id} className="border-b border-[var(--udemy-border)]">
                  <div className="bg-[var(--udemy-surface)] px-4 py-3 text-xs font-extrabold uppercase tracking-wide text-[var(--udemy-black)]">
                    {sec.title}
                  </div>
                  <ul className="divide-y divide-[var(--udemy-border)] bg-white">
                    {sec.lectures.map((lec) => {
                      const isCurrent = activeLecture?.id === lec.id;
                      return (
                        <li
                          key={lec.id}
                          className={`flex items-start gap-3 px-4 py-3 text-sm transition-colors ${
                            isCurrent ? "bg-[#F3E8FF]" : "hover:bg-[var(--udemy-surface)]"
                          }`}
                        >
                          <input
                            type="checkbox"
                            checked={lec.is_completed}
                            onChange={(e) =>
                              void saveProgress(
                                lec.id,
                                lec.watched_seconds,
                                e.target.checked
                              )
                            }
                            className="mt-1"
                          />
                          <button
                            type="button"
                            onClick={() => setActiveLectureId(lec.id)}
                            className="flex-1 text-left"
                          >
                            <p className="font-semibold text-[var(--udemy-black)]">
                              {lec.title}
                            </p>
                            <p className="mt-1 flex items-center gap-2 text-xs text-[var(--udemy-muted)]">
                              {lec.content_type === "VID" ? (
                                <PlayCircle className="h-3.5 w-3.5" />
                              ) : lec.content_type === "QUIZ" ? (
                                <HelpCircle className="h-3.5 w-3.5 text-[var(--udemy-purple)]" />
                              ) : (
                                <FileText className="h-3.5 w-3.5" />
                              )}
                              <span>{formatDuration(lec.duration_sec)}</span>
                            </p>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              ))}
            </div>
          </aside>
        ) : null}
      </div>
    </div>
  );
}
