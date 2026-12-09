"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Check, Star } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { CourseThumbnail } from "@/components/CourseThumbnail";
import { useCart } from "@/contexts/CartContext";
import type { CourseListItem } from "@/lib/types";
import { formatPrice, levelLabel } from "@/lib/utils";

export function CourseCard({
  course,
  showPopover = true,
}: {
  course: CourseListItem;
  showPopover?: boolean;
}) {
  const { addToCart, cart } = useCart();
  const [adding, setAdding] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  const inCart = cart.items.some((item) => item.course_id === course.id);
  const isBestseller = course.total_students >= 2000 || course.avg_rating >= 4.8;

  const handleAdd = async (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setAdding(true);
    setFeedback(null);
    try {
      await addToCart(course.id);
      setFeedback("Added to cart");
    } catch (err) {
      setFeedback((err as Error).message);
    } finally {
      setAdding(false);
    }
  };

  return (
    <div className="group relative flex h-full flex-col">
      <Link
        href={`/courses/${course.slug}`}
        className="flex h-full flex-col border border-transparent transition-colors hover:border-[var(--udemy-border)]"
      >
        <CourseThumbnail
          src={course.thumbnail_url}
          title={course.title}
          className="aspect-video w-full border border-[var(--udemy-border)]"
        />

        <div className="flex flex-1 flex-col pt-2.5">
          <h3 className="line-clamp-2 text-base font-bold leading-snug text-[var(--udemy-black)]">
            {course.title}
          </h3>
          <p className="mt-1 truncate text-xs text-[var(--udemy-muted)]">
            {course.instructor_name ?? "Expert Instructor"}
          </p>

          <div className="mt-1.5 flex items-center gap-1.5">
            <span className="text-sm font-bold text-[var(--udemy-rating)]">
              {course.avg_rating.toFixed(1)}
            </span>
            <div className="flex items-center text-[var(--udemy-rating)]">
              {Array.from({ length: 5 }).map((_, i) => (
                <Star
                  key={i}
                  className={`h-3.5 w-3.5 ${
                    i < Math.round(course.avg_rating)
                      ? "fill-[var(--udemy-rating)]"
                      : "text-neutral-300"
                  }`}
                />
              ))}
            </div>
            <span className="text-xs text-[var(--udemy-muted)]">
              ({course.total_students.toLocaleString()})
            </span>
          </div>

          <div className="mt-1.5 flex items-center gap-2">
            <span className="text-base font-bold text-[var(--udemy-black)]">
              {formatPrice(course.price)}
            </span>
            <span className="text-xs text-[var(--udemy-muted)]">
              • {levelLabel(course.level)}
            </span>
          </div>

          {isBestseller ? (
            <div className="mt-2">
              <Badge variant="bestseller">Bestseller</Badge>
            </div>
          ) : null}
        </div>
      </Link>

      {showPopover ? (
        <div className="pointer-events-none invisible absolute left-0 top-full z-30 mt-2 hidden w-72 border border-[var(--udemy-border)] bg-white p-4 opacity-0 shadow-xl transition-all duration-150 group-hover:pointer-events-auto group-hover:visible group-hover:opacity-100 lg:block">
          <p className="text-sm font-bold text-[var(--udemy-black)]">
            {course.title}
          </p>
          <p className="mt-1 text-xs font-semibold text-emerald-700">
            {levelLabel(course.level)} • {course.language}
          </p>
          <p className="mt-2 line-clamp-3 text-xs text-[var(--udemy-muted)]">
            {course.subtitle || "Master real-world production skills step by step."}
          </p>
          <ul className="mt-3 space-y-1.5 text-xs text-[var(--udemy-black)]">
            <li className="flex items-start gap-1.5">
              <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--udemy-black)]" />
              <span>Hands-on architecture &amp; production patterns</span>
            </li>
            <li className="flex items-start gap-1.5">
              <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--udemy-black)]" />
              <span>Interactive quizzes &amp; verified PDF certificate</span>
            </li>
          </ul>
          <div className="mt-4">
            <Button
              size="sm"
              className="w-full"
              disabled={adding || inCart}
              onClick={handleAdd}
            >
              {inCart ? "In Cart" : adding ? "Adding..." : "Add to cart"}
            </Button>
            {feedback ? (
              <p className="mt-1.5 text-center text-[11px] font-medium text-[var(--udemy-purple-deep)]">
                {feedback}
              </p>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}
