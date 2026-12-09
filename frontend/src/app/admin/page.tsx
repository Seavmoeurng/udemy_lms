"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  CheckCircle,
  DollarSign,
  Eye,
  ShieldAlert,
  ShoppingBag,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/contexts/AuthContext";
import { ApiError, apiRequest } from "@/lib/api";
import type { AdminDashboard, PendingCourseItem } from "@/lib/types";
import { formatPrice, levelLabel } from "@/lib/utils";

export default function AdminModerationPage() {
  const { user, loading: authLoading } = useAuth();

  const [dashboard, setDashboard] = useState<AdminDashboard | null>(null);
  const [pending, setPending] = useState<PendingCourseItem[]>([]);
  const [previewItem, setPreviewItem] = useState<PendingCourseItem | null>(null);
  const [feedback, setFeedback] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadAdminData = useCallback(async () => {
    try {
      const [dash, pend] = await Promise.all([
        apiRequest<AdminDashboard>("/admin/dashboard"),
        apiRequest<PendingCourseItem[]>("/admin/courses/pending"),
      ]);
      setDashboard(dash);
      setPending(pend);
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError ? err.detail : "Failed to load admin metrics."
      );
    }
  }, []);

  useEffect(() => {
    if (user?.role === "ADMIN") {
      void loadAdminData();
    }
  }, [user, loadAdminData]);

  const handleReview = async (
    courseId: string,
    action: "APPROVE" | "REJECT",
    note?: string
  ) => {
    setBusyId(courseId);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await apiRequest(`/admin/courses/${courseId}/review`, {
        method: "PATCH",
        body: JSON.stringify({
          action,
          feedback: note || undefined,
        }),
      });
      setPreviewItem(null);
      setFeedback("");
      setStatusMsg(
        action === "APPROVE"
          ? "Course approved and published to catalog!"
          : "Course returned to instructor as DRAFT with feedback."
      );
      await loadAdminData();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Review action failed.");
    } finally {
      setBusyId(null);
    }
  };

  if (authLoading) {
    return <div className="udemy-container py-16 text-sm">Loading...</div>;
  }

  if (!user || user.role !== "ADMIN") {
    return (
      <div className="udemy-container py-20 text-center">
        <ShieldAlert className="mx-auto h-12 w-12 text-red-600" />
        <h1 className="mt-3 text-2xl font-bold">Admin Console Access Required</h1>
        <p className="mt-2 text-sm text-[var(--udemy-muted)]">
          Sign in with an Admin account (admin@udemy-clone.local) to review pending courses and platform revenue.
        </p>
        <Link href="/login" className="mt-5 inline-block">
          <Button>Log in as Admin</Button>
        </Link>
      </div>
    );
  }

  return (
    <div className="udemy-container py-10">
      <h1 className="text-3xl font-extrabold">Admin Moderation &amp; Revenue</h1>
      <p className="mt-1 text-sm text-[var(--udemy-muted)]">
        Approve pending courses and monitor real-time platform GMV and instructor revenue split.
      </p>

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

      {/* KPI Cards */}
      <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center justify-between text-sm text-[var(--udemy-muted)]">
              <span>Gross Merchandise Value</span>
              <DollarSign className="h-4 w-4 text-[var(--udemy-purple)]" />
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-extrabold">
              {formatPrice(dashboard?.gmv ?? 0)}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center justify-between text-sm text-[var(--udemy-muted)]">
              <span>Paid Orders / Enrollments</span>
              <ShoppingBag className="h-4 w-4 text-[var(--udemy-purple)]" />
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-extrabold">
              {dashboard?.total_paid_orders ?? 0} ({dashboard?.total_items_sold ?? 0} items)
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center justify-between text-sm text-[var(--udemy-muted)]">
              <span>Platform Net Revenue</span>
              <DollarSign className="h-4 w-4 text-emerald-600" />
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-extrabold">
              {formatPrice(dashboard?.platform_net_revenue ?? 0)}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center justify-between text-sm text-[var(--udemy-muted)]">
              <span>Instructor Payouts</span>
              <DollarSign className="h-4 w-4 text-[var(--udemy-rating)]" />
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-extrabold">
              {formatPrice(dashboard?.instructor_payout_total ?? 0)}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Pending Review Queue */}
      <section className="mt-10">
        <h2 className="text-xl font-bold">
          Pending Course Moderation Queue ({pending.length})
        </h2>

        {pending.length === 0 ? (
          <div className="mt-4 border border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-8 text-center text-sm text-[var(--udemy-muted)]">
            All caught up! No courses are currently awaiting review.
          </div>
        ) : (
          <div className="mt-4 space-y-4">
            {pending.map((item) => (
              <div
                key={item.id}
                className="flex flex-col justify-between gap-4 border border-[var(--udemy-border)] bg-white p-5 sm:flex-row sm:items-center"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <Badge variant="warning">PENDING REVIEW</Badge>
                    <span className="text-xs text-[var(--udemy-muted)]">
                      {item.category.name} • {levelLabel(item.level)}
                    </span>
                  </div>
                  <h3 className="mt-2 text-lg font-bold">{item.title}</h3>
                  <p className="mt-1 text-xs text-[var(--udemy-muted)]">
                    Instructor: <strong>{item.instructor.full_name}</strong> •{" "}
                    {item.total_sections} sections • {item.total_lectures} lectures •{" "}
                    {formatPrice(item.price)}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setPreviewItem(item);
                      setFeedback("");
                    }}
                  >
                    <Eye className="mr-1.5 h-4 w-4" /> Preview
                  </Button>
                  <Button
                    size="sm"
                    disabled={busyId === item.id}
                    onClick={() => void handleReview(item.id, "APPROVE")}
                  >
                    <CheckCircle className="mr-1.5 h-4 w-4" /> Approve
                  </Button>
                  <Button
                    size="sm"
                    variant="destructive"
                    disabled={busyId === item.id}
                    onClick={() =>
                      void handleReview(
                        item.id,
                        "REJECT",
                        "Please expand curriculum and preview video."
                      )
                    }
                  >
                    <XCircle className="mr-1.5 h-4 w-4" /> Reject
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Preview & Custom Feedback Modal */}
      <Dialog
        open={previewItem !== null}
        onClose={() => setPreviewItem(null)}
        title={previewItem ? `Review: ${previewItem.title}` : "Course Preview"}
      >
        {previewItem ? (
          <div className="space-y-4 text-sm">
            <p className="text-[var(--udemy-muted)]">{previewItem.subtitle}</p>
            <div className="grid grid-cols-2 gap-3 border border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-4 text-xs">
              <div>
                <strong>Instructor:</strong> {previewItem.instructor.full_name}
              </div>
              <div>
                <strong>Price:</strong> {formatPrice(previewItem.price)}
              </div>
              <div>
                <strong>Sections:</strong> {previewItem.total_sections}
              </div>
              <div>
                <strong>Lectures:</strong> {previewItem.total_lectures}
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold uppercase">
                Reviewer Feedback
              </label>
              <Input
                value={feedback}
                onChange={(e) => setFeedback(e.target.value)}
                placeholder="Optional approval note or required rejection feedback..."
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button
                variant="destructive"
                disabled={busyId === previewItem.id}
                onClick={() =>
                  void handleReview(
                    previewItem.id,
                    "REJECT",
                    feedback || "Needs revisions before publishing."
                  )
                }
              >
                Reject to Draft
              </Button>
              <Button
                disabled={busyId === previewItem.id}
                onClick={() =>
                  void handleReview(previewItem.id, "APPROVE", feedback)
                }
              >
                Approve &amp; Publish
              </Button>
            </div>
          </div>
        ) : null}
      </Dialog>
    </div>
  );
}
