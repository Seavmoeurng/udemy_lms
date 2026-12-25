"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  DollarSign,
  Film,
  Plus,
  Send,
  UploadCloud,
  Users,
} from "lucide-react";
import { QuizEditor } from "@/components/QuizEditor";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { useAuth } from "@/contexts/AuthContext";
import { ApiError, apiRequest, uploadFileToPresignedUrl } from "@/lib/api";
import type {
  CategoryNode,
  CourseDetail,
  CourseLevel,
  CourseListItem,
  Lecture,
  LectureContentType,
  PresignUploadResponse,
  Section,
} from "@/lib/types";
import { formatPrice } from "@/lib/utils";

export default function InstructorStudioPage() {
  const { user, loading: authLoading } = useAuth();

  const [courses, setCourses] = useState<CourseListItem[]>([]);
  const [categories, setCategories] = useState<CategoryNode[]>([]);
  const [selectedCourse, setSelectedCourse] = useState<CourseDetail | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Create draft form
  const [title, setTitle] = useState("");
  const [subtitle, setSubtitle] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [price, setPrice] = useState("49.99");
  const [level, setLevel] = useState<CourseLevel>("INT");
  const [creating, setCreating] = useState(false);

  // Section & Lecture builder
  const [newSectionTitle, setNewSectionTitle] = useState("");
  const [activeSectionId, setActiveSectionId] = useState("");
  const [lecTitle, setLecTitle] = useState("");
  const [lecType, setLecType] = useState<LectureContentType>("VID");
  const [lecArticle, setLecArticle] = useState("");
  const [lecPreview, setLecPreview] = useState(true);

  const [quizLecture, setQuizLecture] = useState<Lecture | null>(null);

  // Direct MinIO MP4 Upload
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadPct, setUploadPct] = useState(0);
  const [uploading, setUploading] = useState(false);
  const [uploadedMediaId, setUploadedMediaId] = useState<string | null>(null);

  const loadCourses = useCallback(async () => {
    const list = await apiRequest<CourseListItem[]>("/instructor/courses");
    setCourses(list);
  }, []);

  useEffect(() => {
    apiRequest<CategoryNode[]>("/categories", { skipAuth: true })
      .then((cats) => {
        setCategories(cats);
        const firstLeaf = cats[0]?.children[0]?.id ?? cats[0]?.id ?? "";
        setCategoryId((prev) => prev || firstLeaf);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (user?.role === "INSTRUCTOR") {
      void loadCourses();
    }
  }, [user, loadCourses]);

  const selectCourseForEditing = async (c: CourseListItem) => {
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const detail = await apiRequest<CourseDetail>(`/courses/${c.slug}`);
      setSelectedCourse(detail);
      if (detail.sections.length > 0) setActiveSectionId(detail.sections[0].id);
    } catch {
      // Draft/REV courses are loaded via PATCH/internal fallback:
      const updated = await apiRequest<CourseDetail>(`/instructor/courses/${c.id}`, {
        method: "PATCH",
        body: JSON.stringify({}),
      });
      setSelectedCourse(updated);
      if (updated.sections.length > 0) setActiveSectionId(updated.sections[0].id);
    }
  };

  const handleCreateDraft = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const created = await apiRequest<CourseDetail>("/instructor/courses", {
        method: "POST",
        body: JSON.stringify({
          title,
          subtitle,
          category_id: categoryId,
          price: Number(price),
          level,
        }),
      });
      setTitle("");
      setSubtitle("");
      setSelectedCourse(created);
      await loadCourses();
      setStatusMsg(`Created draft "${created.title}". Add sections & lectures below.`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Failed to create course.");
    } finally {
      setCreating(false);
    }
  };

  const handleAddSection = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCourse || !newSectionTitle.trim()) return;
    setErrorMsg(null);
    try {
      const sections = await apiRequest<Section[]>(
        `/instructor/courses/${selectedCourse.id}/sections`,
        {
          method: "POST",
          body: JSON.stringify({ title: newSectionTitle.trim() }),
        }
      );
      setSelectedCourse((prev) => (prev ? { ...prev, sections } : prev));
      setNewSectionTitle("");
      if (sections.length > 0) {
        setActiveSectionId(sections[sections.length - 1].id);
      }
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Could not add section.");
    }
  };

  const handleMoveSection = async (index: number, delta: -1 | 1) => {
    if (!selectedCourse) return;
    const targetIdx = index + delta;
    if (targetIdx < 0 || targetIdx >= selectedCourse.sections.length) return;
    const copy = [...selectedCourse.sections];
    const [moved] = copy.splice(index, 1);
    copy.splice(targetIdx, 0, moved);

    const reorder = copy.map((sec, idx) => ({ id: sec.id, sort_order: idx + 1 }));
    const updated = await apiRequest<Section[]>(
      `/instructor/courses/${selectedCourse.id}/sections`,
      {
        method: "POST",
        body: JSON.stringify({ reorder }),
      }
    );
    setSelectedCourse((prev) => (prev ? { ...prev, sections: updated } : prev));
  };

  const handleUploadVideo = async () => {
    if (!selectedFile) return;
    setUploading(true);
    setUploadPct(0);
    setErrorMsg(null);
    try {
      const presign = await apiRequest<PresignUploadResponse>(
        "/media/presign-upload",
        { method: "POST", body: JSON.stringify({}) }
      );
      await uploadFileToPresignedUrl(presign.upload_url, selectedFile, setUploadPct);
      await apiRequest(`/media/${presign.media_id}/done`, {
        method: "POST",
        body: JSON.stringify({ object_key: presign.object_key }),
      });
      setUploadedMediaId(presign.media_id);
      setStatusMsg(
        `Uploaded to MinIO & queued FFmpeg HLS transcode (media_id: ${presign.media_id}).`
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleAddLecture = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCourse || !activeSectionId || !lecTitle.trim()) return;
    setErrorMsg(null);
    try {
      const lec = await apiRequest<Lecture>(
        `/instructor/sections/${activeSectionId}/lectures`,
        {
          method: "POST",
          body: JSON.stringify({
            title: lecTitle.trim(),
            content_type: lecType,
            article_content: lecType === "ART" ? lecArticle : null,
            media_id: lecType === "VID" ? uploadedMediaId : null,
            is_free_preview: lecPreview,
          }),
        }
      );
      setLecTitle("");
      setLecArticle("");
      setUploadedMediaId(null);
      setSelectedFile(null);
      setUploadPct(0);
      setSelectedCourse((prev) =>
        prev
          ? {
              ...prev,
              sections: prev.sections.map((s) =>
                s.id === activeSectionId
                  ? { ...s, lectures: [...s.lectures, lec] }
                  : s
              ),
            }
          : prev
      );
      setStatusMsg("Lecture attached to section.");
      if (lec.content_type === "QUIZ") setQuizLecture(lec);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Failed to add lecture.");
    }
  };

  const handleSubmitForReview = async () => {
    if (!selectedCourse) return;
    setErrorMsg(null);
    try {
      const updated = await apiRequest<CourseDetail>(
        `/instructor/courses/${selectedCourse.id}/submit`,
        { method: "POST", body: JSON.stringify({}) }
      );
      setSelectedCourse(updated);
      await loadCourses();
      setStatusMsg("Course submitted to Admin Moderation queue (status: REV)!");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Submission failed.");
    }
  };

  if (authLoading) {
    return <div className="udemy-container py-16 text-sm">Loading...</div>;
  }

  if (!user || user.role !== "INSTRUCTOR") {
    return (
      <div className="udemy-container py-20 text-center">
        <h1 className="text-2xl font-bold">Instructor Access Required</h1>
        <p className="mt-2 text-sm text-[var(--udemy-muted)]">
          Sign in with an Instructor account (e.g. instructor1@udemy-clone.local) to access the studio.
        </p>
        <Link href="/login" className="mt-5 inline-block">
          <Button>Log in as Instructor</Button>
        </Link>
      </div>
    );
  }

  const totalStudents = courses.reduce((acc, c) => acc + c.total_students, 0);
  const estGross = courses.reduce((acc, c) => acc + c.total_students * c.price, 0);

  return (
    <div className="udemy-container py-10">
      {quizLecture ? (
        <QuizEditor
          key={quizLecture.id}
          lectureId={quizLecture.id}
          lectureTitle={quizLecture.title}
          onClose={() => setQuizLecture(null)}
          onSaved={(count) => {
            setQuizLecture(null);
            setErrorMsg(null);
            setStatusMsg(
              `Saved "${quizLecture.title}" with ${count} question${count === 1 ? "" : "s"}.`
            );
          }}
        />
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--udemy-border)] pb-5">
        <div>
          <h1 className="text-3xl font-extrabold">Instructor Studio</h1>
          <p className="mt-1 text-sm text-[var(--udemy-muted)]">
            Create courses, upload adaptive HLS lectures directly to MinIO, and submit for admin review.
          </p>
        </div>
      </div>

      {/* Revenue Split KPI Cards */}
      <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center justify-between text-sm text-[var(--udemy-muted)]">
              <span>Published &amp; Draft Courses</span>
              <Film className="h-4 w-4 text-[var(--udemy-purple)]" />
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-extrabold">{courses.length}</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center justify-between text-sm text-[var(--udemy-muted)]">
              <span>Total Enrolled Students</span>
              <Users className="h-4 w-4 text-[var(--udemy-purple)]" />
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-extrabold">{totalStudents.toLocaleString()}</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center justify-between text-sm text-[var(--udemy-muted)]">
              <span>Est. Organic Share (37%)</span>
              <DollarSign className="h-4 w-4 text-emerald-600" />
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-extrabold">{formatPrice(estGross * 0.37)}</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center justify-between text-sm text-[var(--udemy-muted)]">
              <span>Referral Coupon Share (97%)</span>
              <DollarSign className="h-4 w-4 text-[var(--udemy-purple)]" />
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-extrabold">97.0%</p>
            <p className="text-xs text-[var(--udemy-muted)]">Code: INSTRUCTOR97</p>
          </CardContent>
        </Card>
      </div>

      {statusMsg ? (
        <div className="mt-6 border border-emerald-300 bg-emerald-50 p-3 text-sm font-semibold text-emerald-900">
          {statusMsg}
        </div>
      ) : null}
      {errorMsg ? (
        <div className="mt-6 border border-red-300 bg-red-50 p-3 text-sm font-semibold text-red-700">
          {errorMsg}
        </div>
      ) : null}

      <div className="mt-8 grid gap-8 lg:grid-cols-12">
        {/* Left: Course List + Create Draft */}
        <div className="space-y-6 lg:col-span-5">
          <div className="border border-[var(--udemy-border)] bg-white p-5">
            <h2 className="text-lg font-bold">Create New Draft Course</h2>
            <form onSubmit={handleCreateDraft} className="mt-4 space-y-3">
              <Input
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Course title (e.g. Go Distributed Tracing)"
              />
              <Input
                value={subtitle}
                onChange={(e) => setSubtitle(e.target.value)}
                placeholder="Short subtitle"
              />
              <div className="grid grid-cols-2 gap-3">
                <select
                  value={categoryId}
                  onChange={(e) => setCategoryId(e.target.value)}
                  className="h-11 border border-[var(--udemy-black)] bg-white px-2 text-xs font-semibold"
                >
                  {categories.map((p) => (
                    <optgroup key={p.id} label={p.name}>
                      {p.children.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.name}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </select>
                <select
                  value={level}
                  onChange={(e) => setLevel(e.target.value as CourseLevel)}
                  className="h-11 border border-[var(--udemy-black)] bg-white px-2 text-xs font-semibold"
                >
                  <option value="BEG">Beginner</option>
                  <option value="INT">Intermediate</option>
                  <option value="ADV">Expert</option>
                </select>
              </div>
              <Input
                type="number"
                step="0.01"
                min="0"
                value={price}
                onChange={(e) => setPrice(e.target.value)}
                placeholder="Price USD"
              />
              <Button type="submit" className="w-full" disabled={creating}>
                <Plus className="mr-1.5 h-4 w-4" />
                {creating ? "Creating..." : "Create Draft Course"}
              </Button>
            </form>
          </div>

          <div className="border border-[var(--udemy-border)] bg-white p-5">
            <h2 className="text-lg font-bold">My Courses</h2>
            <ul className="mt-4 divide-y divide-[var(--udemy-border)]">
              {courses.map((c) => (
                <li key={c.id} className="flex items-center justify-between gap-3 py-3">
                  <div>
                    <p className="text-sm font-bold">{c.title}</p>
                    <div className="mt-1 flex items-center gap-2">
                      <Badge
                        variant={
                          c.status === "PUB"
                            ? "success"
                            : c.status === "REV"
                              ? "warning"
                              : "outline"
                        }
                      >
                        {c.status}
                      </Badge>
                      <span className="text-xs text-[var(--udemy-muted)]">
                        {formatPrice(c.price)}
                      </span>
                    </div>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => void selectCourseForEditing(c)}
                  >
                    Manage
                  </Button>
                </li>
              ))}
            </ul>
          </div>
        </div>

        {/* Right: Curriculum & MinIO Video Uploader */}
        <div className="lg:col-span-7">
          {!selectedCourse ? (
            <div className="border border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-12 text-center text-sm text-[var(--udemy-muted)]">
              Select a course or create a new draft to build sections, upload MP4 lectures to MinIO, and submit for admin review.
            </div>
          ) : (
            <div className="space-y-6 border border-[var(--udemy-border)] bg-white p-6">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--udemy-border)] pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="text-xl font-bold">{selectedCourse.title}</h2>
                    <Badge
                      variant={
                        selectedCourse.status === "PUB"
                          ? "success"
                          : selectedCourse.status === "REV"
                            ? "warning"
                            : "outline"
                      }
                    >
                      {selectedCourse.status}
                    </Badge>
                  </div>
                  {selectedCourse.review_feedback ? (
                    <p className="mt-1 text-xs text-amber-800">
                      Admin feedback: {selectedCourse.review_feedback}
                    </p>
                  ) : null}
                </div>

                {selectedCourse.status === "DRAFT" ? (
                  <Button onClick={() => void handleSubmitForReview()}>
                    <Send className="mr-1.5 h-4 w-4" /> Submit for Review
                  </Button>
                ) : null}
              </div>

              {/* Section Builder */}
              <div>
                <h3 className="text-sm font-bold uppercase text-[var(--udemy-muted)]">
                  Sections ({selectedCourse.sections.length})
                </h3>
                <form onSubmit={handleAddSection} className="mt-2 flex gap-2">
                  <Input
                    value={newSectionTitle}
                    onChange={(e) => setNewSectionTitle(e.target.value)}
                    placeholder="New section title"
                  />
                  <Button type="submit" variant="secondary">
                    Add Section
                  </Button>
                </form>

                <div className="mt-4 space-y-3">
                  {selectedCourse.sections.map((sec, idx) => (
                    <div
                      key={sec.id}
                      className="border border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-3"
                    >
                      <div className="flex items-center justify-between">
                        <button
                          type="button"
                          onClick={() => setActiveSectionId(sec.id)}
                          className={`text-sm font-bold ${
                            activeSectionId === sec.id
                              ? "text-[var(--udemy-purple-deep)] underline"
                              : "text-[var(--udemy-black)]"
                          }`}
                        >
                          {idx + 1}. {sec.title} ({sec.lectures.length} lectures)
                        </button>
                        <div className="flex gap-1">
                          <button
                            type="button"
                            onClick={() => void handleMoveSection(idx, -1)}
                            className="border border-[var(--udemy-border)] bg-white p-1"
                            title="Move up"
                          >
                            <ArrowUp className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleMoveSection(idx, 1)}
                            className="border border-[var(--udemy-border)] bg-white p-1"
                            title="Move down"
                          >
                            <ArrowDown className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                      {sec.lectures.length > 0 ? (
                        <ul className="mt-2 space-y-1 pl-4 text-xs text-[var(--udemy-muted)]">
                          {sec.lectures.map((l) => (
                            <li key={l.id}>
                              • [{l.content_type}] {l.title}
                              {l.media_id ? ` (media: ${l.media_id.slice(0, 8)}...)` : ""}
                              {l.content_type === "QUIZ" ? (
                                <button
                                  type="button"
                                  onClick={() => setQuizLecture(l)}
                                  className="ml-2 font-bold text-[var(--udemy-purple-deep)] underline"
                                >
                                  Edit questions
                                </button>
                              ) : null}
                            </li>
                          ))}
                        </ul>
                      ) : null}
                    </div>
                  ))}
                </div>
              </div>

              {/* Direct-to-MinIO Video Uploader + Lecture Attachment */}
              {selectedCourse.sections.length > 0 ? (
                <div className="border-t border-[var(--udemy-border)] pt-5">
                  <h3 className="text-sm font-bold uppercase text-[var(--udemy-muted)]">
                    Add Lecture to Selected Section
                  </h3>

                  <div className="mt-3 space-y-3 border border-dashed border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-4">
                    <p className="flex items-center gap-2 text-xs font-bold">
                      <UploadCloud className="h-4 w-4 text-[var(--udemy-purple)]" />
                      Step 1: Direct-to-MinIO MP4 Upload (Optional for Video Lectures)
                    </p>
                    <div className="flex flex-wrap items-center gap-3">
                      <input
                        type="file"
                        accept="video/mp4,video/*"
                        onChange={(e) =>
                          setSelectedFile(e.target.files?.[0] ?? null)
                        }
                        className="text-xs"
                      />
                      <Button
                        type="button"
                        size="sm"
                        disabled={!selectedFile || uploading}
                        onClick={() => void handleUploadVideo()}
                      >
                        {uploading ? `Uploading ${uploadPct}%` : "Upload to MinIO"}
                      </Button>
                    </div>
                    {uploading || uploadPct > 0 ? <Progress value={uploadPct} /> : null}
                    {uploadedMediaId ? (
                      <p className="flex items-center gap-1.5 font-mono text-xs text-emerald-700">
                        <CheckCircle2 className="h-4 w-4" />
                        Ready to attach media_id: {uploadedMediaId}
                      </p>
                    ) : null}
                  </div>

                  <form onSubmit={handleAddLecture} className="mt-4 space-y-3">
                    <select
                      value={activeSectionId}
                      onChange={(e) => setActiveSectionId(e.target.value)}
                      className="h-11 w-full border border-[var(--udemy-black)] bg-white px-3 text-sm"
                    >
                      {selectedCourse.sections.map((s) => (
                        <option key={s.id} value={s.id}>
                          Section: {s.title}
                        </option>
                      ))}
                    </select>

                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                      <Input
                        required
                        className="sm:col-span-2"
                        value={lecTitle}
                        onChange={(e) => setLecTitle(e.target.value)}
                        placeholder="Lecture title"
                      />
                      <select
                        value={lecType}
                        onChange={(e) =>
                          setLecType(e.target.value as LectureContentType)
                        }
                        className="h-11 border border-[var(--udemy-black)] bg-white px-2 text-sm font-semibold"
                      >
                        <option value="VID">Video (VID)</option>
                        <option value="ART">Article (ART)</option>
                        <option value="QUIZ">Quiz (QUIZ)</option>
                      </select>
                    </div>

                    {lecType === "ART" ? (
                      <textarea
                        rows={3}
                        value={lecArticle}
                        onChange={(e) => setLecArticle(e.target.value)}
                        placeholder="Markdown or plain text article content..."
                        className="w-full border border-[var(--udemy-black)] p-3 text-sm"
                      />
                    ) : null}

                    <label className="flex items-center gap-2 text-xs font-semibold">
                      <input
                        type="checkbox"
                        checked={lecPreview}
                        onChange={(e) => setLecPreview(e.target.checked)}
                      />
                      Allow Free Preview
                    </label>

                    <Button type="submit" variant="secondary">
                      Attach Lecture
                    </Button>
                  </form>
                </div>
              ) : null}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
