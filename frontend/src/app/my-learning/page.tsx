"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Award, PlayCircle, Receipt } from "lucide-react";
import { CourseThumbnail } from "@/components/CourseThumbnail";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Tabs } from "@/components/ui/tabs";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest } from "@/lib/api";
import type { EnrollmentCourseItem, OrderResponse } from "@/lib/types";
import { formatPrice } from "@/lib/utils";

export default function MyLearningPage() {
  const { user, loading: authLoading } = useAuth();
  const [tab, setTab] = useState("courses");
  const [enrollments, setEnrollments] = useState<EnrollmentCourseItem[]>([]);
  const [orders, setOrders] = useState<OrderResponse[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!user) {
      setLoading(false);
      return;
    }

    setLoading(true);
    Promise.all([
      apiRequest<EnrollmentCourseItem[]>("/enrollments/me").catch(() => []),
      user.role === "STUDENT"
        ? apiRequest<OrderResponse[]>("/orders").catch(() => [])
        : Promise.resolve([]),
    ])
      .then(([enrs, ords]) => {
        setEnrollments(enrs);
        setOrders(ords);
      })
      .finally(() => setLoading(false));
  }, [user]);

  if (authLoading || loading) {
    return (
      <div className="udemy-container py-16 text-sm text-[var(--udemy-muted)]">
        Loading your dashboard...
      </div>
    );
  }

  if (!user) {
    return (
      <div className="udemy-container py-20 text-center">
        <h1 className="text-2xl font-bold">Sign in to view your learning dashboard</h1>
        <Link href="/login" className="mt-5 inline-block">
          <Button>Log in</Button>
        </Link>
      </div>
    );
  }

  return (
    <div>
      <section className="bg-[var(--udemy-black)] py-10 text-white">
        <div className="udemy-container">
          <h1 className="text-3xl font-extrabold">My learning</h1>
          <p className="mt-1 text-sm text-neutral-300">
            Welcome back, {user.full_name} ({user.role})
          </p>
          <Tabs
            dark
            className="mt-6"
            active={tab}
            onChange={setTab}
            tabs={[
              { key: "courses", label: `All courses (${enrollments.length})` },
              { key: "orders", label: `Purchase History (${orders.length})` },
            ]}
          />
        </div>
      </section>

      <section className="udemy-container py-10">
        {tab === "courses" ? (
          enrollments.length === 0 ? (
            <div className="border border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-12 text-center">
              <p className="font-bold">You are not enrolled in any courses yet.</p>
              <Link href="/courses" className="mt-4 inline-block">
                <Button>Explore courses</Button>
              </Link>
            </div>
          ) : (
            <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
              {enrollments.map((enr) => (
                <div
                  key={enr.enrollment_id}
                  className="flex flex-col border border-[var(--udemy-border)] bg-white"
                >
                  <CourseThumbnail
                    src={enr.thumbnail_url}
                    title={enr.course_title}
                    className="aspect-video w-full border-b border-[var(--udemy-border)]"
                  />
                  <div className="flex flex-1 flex-col p-4">
                    <h3 className="line-clamp-2 font-bold text-[var(--udemy-black)]">
                      {enr.course_title}
                    </h3>

                    <div className="mt-4">
                      <div className="mb-1 flex justify-between text-xs font-bold">
                        <span>{Math.round(enr.progress_pct)}% complete</span>
                        {enr.completed_at ? (
                          <span className="text-emerald-700">Completed</span>
                        ) : null}
                      </div>
                      <Progress value={enr.progress_pct} />
                    </div>

                    <div className="mt-5 flex flex-wrap gap-2 pt-2">
                      <Link href={`/learn/${enr.course_id}`} className="flex-1">
                        <Button size="sm" className="w-full">
                          <PlayCircle className="mr-1.5 h-4 w-4" />
                          {enr.progress_pct > 0 ? "Resume" : "Start learning"}
                        </Button>
                      </Link>
                      {enr.certificate_code ? (
                        <Link href={`/certificates/${enr.certificate_code}`}>
                          <Button size="sm" variant="outline">
                            <Award className="mr-1 h-4 w-4 text-[var(--udemy-purple)]" />
                            Cert
                          </Button>
                        </Link>
                      ) : null}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )
        ) : orders.length === 0 ? (
          <div className="border border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-12 text-center">
            <Receipt className="mx-auto h-10 w-10 text-[var(--udemy-muted)]" />
            <p className="mt-3 font-bold">No purchases found yet.</p>
          </div>
        ) : (
          <div className="space-y-4">
            {orders.map((ord) => (
              <div
                key={ord.id}
                className="border border-[var(--udemy-border)] bg-white p-5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--udemy-border)] pb-3">
                  <div>
                    <span className="font-mono text-xs text-[var(--udemy-muted)]">
                      Order #{ord.id}
                    </span>
                    <p className="text-xs text-[var(--udemy-muted)]">
                      {new Date(ord.created_at).toLocaleString()}
                    </p>
                  </div>
                  <div className="flex items-center gap-3">
                    <Badge variant={ord.status === "PAID" ? "success" : "warning"}>
                      {ord.status}
                    </Badge>
                    <span className="text-lg font-extrabold">
                      {formatPrice(ord.total_amount)}
                    </span>
                  </div>
                </div>
                <ul className="mt-3 space-y-2 text-sm">
                  {ord.items.map((item) => (
                    <li key={item.id} className="flex justify-between">
                      <span className="font-medium">{item.course_title}</span>
                      <span className="font-mono text-xs">
                        {formatPrice(item.unit_price)}{" "}
                        {item.coupon_code ? `(${item.coupon_code})` : ""}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
