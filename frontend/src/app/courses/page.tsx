"use client";

import React, { Suspense, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { SlidersHorizontal, Star, X } from "lucide-react";
import { CourseCard } from "@/components/CourseCard";
import { Button } from "@/components/ui/button";
import { apiRequest } from "@/lib/api";
import type { CategoryNode, PaginatedCourses } from "@/lib/types";
import { levelLabel } from "@/lib/utils";

function CoursesContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const q = searchParams.get("q") ?? "";
  const category = searchParams.get("category") ?? "";
  const level = searchParams.get("level") ?? "";
  const minRating = searchParams.get("min_rating") ?? "";
  const maxPrice = searchParams.get("max_price") ?? "";
  const sort = searchParams.get("sort") ?? "popular";
  const page = Number(searchParams.get("page") ?? "1") || 1;

  const [categories, setCategories] = useState<CategoryNode[]>([]);
  const [data, setData] = useState<PaginatedCourses>({
    items: [],
    total: 0,
    page: 1,
    limit: 12,
    total_pages: 0,
  });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiRequest<CategoryNode[]>("/categories", { skipAuth: true })
      .then(setCategories)
      .catch(() => {});
  }, []);

  useEffect(() => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (category) params.set("category", category);
    if (level) params.set("level", level);
    if (minRating) params.set("min_rating", minRating);
    if (maxPrice) params.set("max_price", maxPrice);
    params.set("sort", sort);
    params.set("page", String(page));
    params.set("limit", "12");

    setLoading(true);
    apiRequest<PaginatedCourses>(`/courses?${params.toString()}`, {
      skipAuth: true,
    })
      .then(setData)
      .catch(() =>
        setData({ items: [], total: 0, page: 1, limit: 12, total_pages: 0 })
      )
      .finally(() => setLoading(false));
  }, [q, category, level, minRating, maxPrice, sort, page]);

  const updateFilter = (updates: Record<string, string>) => {
    const next = new URLSearchParams(searchParams.toString());
    Object.entries(updates).forEach(([k, v]) => {
      if (v) next.set(k, v);
      else next.delete(k);
    });
    if (!("page" in updates)) {
      next.set("page", "1");
    }
    router.push(`/courses?${next.toString()}`);
  };

  const activePills = useMemo(() => {
    const pills: { key: string; label: string }[] = [];
    if (q) pills.push({ key: "q", label: `Search: "${q}"` });
    if (category) pills.push({ key: "category", label: `Category: ${category}` });
    if (level) pills.push({ key: "level", label: `Level: ${levelLabel(level)}` });
    if (minRating) pills.push({ key: "min_rating", label: `Rating ${minRating}+` });
    if (maxPrice) pills.push({ key: "max_price", label: `Under $${maxPrice}` });
    return pills;
  }, [q, category, level, minRating, maxPrice]);

  return (
    <div className="udemy-container py-10">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--udemy-border)] pb-5">
        <div>
          <h1 className="text-2xl font-extrabold text-[var(--udemy-black)] sm:text-3xl">
            {q ? `Results for "${q}"` : "Explore All Courses"}
          </h1>
          <p className="mt-1 text-sm text-[var(--udemy-muted)]">
            {data.total} {data.total === 1 ? "course" : "courses"} found
          </p>
        </div>

        <div className="flex items-center gap-3">
          <label className="text-xs font-bold uppercase text-[var(--udemy-muted)]">
            Sort by
          </label>
          <select
            value={sort}
            onChange={(e) => updateFilter({ sort: e.target.value })}
            className="h-11 border border-[var(--udemy-black)] bg-white px-3 text-sm font-bold text-[var(--udemy-black)]"
          >
            <option value="popular">Most Popular</option>
            <option value="rating">Highest Rated</option>
            <option value="newest">Newest</option>
            <option value="price_asc">Price: Low to High</option>
            <option value="price_desc">Price: High to Low</option>
          </select>
        </div>
      </div>

      {activePills.length > 0 ? (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {activePills.map((pill) => (
            <button
              key={pill.key}
              type="button"
              onClick={() => updateFilter({ [pill.key]: "" })}
              className="inline-flex items-center gap-1.5 border border-[var(--udemy-black)] bg-[var(--udemy-surface)] px-3 py-1 text-xs font-bold text-[var(--udemy-black)] hover:bg-neutral-200"
            >
              <span>{pill.label}</span>
              <X className="h-3.5 w-3.5" />
            </button>
          ))}
          <button
            type="button"
            onClick={() => router.push("/courses")}
            className="ml-2 text-xs font-bold text-[var(--udemy-purple-deep)] underline"
          >
            Clear all filters
          </button>
        </div>
      ) : null}

      <div className="mt-8 grid gap-8 lg:grid-cols-12">
        {/* Filter Sidebar */}
        <aside className="space-y-6 lg:col-span-3">
          <div className="flex items-center gap-2 border-b border-[var(--udemy-border)] pb-3 font-bold">
            <SlidersHorizontal className="h-4 w-4" />
            <span>Filters</span>
          </div>

          {/* Rating */}
          <div className="border-b border-[var(--udemy-border)] pb-5">
            <h3 className="mb-3 text-sm font-bold">Ratings</h3>
            <div className="space-y-2 text-sm">
              {[
                { val: "", label: "Any rating" },
                { val: "4.5", label: "4.5 & up" },
                { val: "4.0", label: "4.0 & up" },
              ].map((opt) => (
                <label key={opt.label} className="flex cursor-pointer items-center gap-2">
                  <input
                    type="radio"
                    name="min_rating"
                    checked={minRating === opt.val}
                    onChange={() => updateFilter({ min_rating: opt.val })}
                  />
                  <Star className="h-3.5 w-3.5 fill-[var(--udemy-rating)] text-[var(--udemy-rating)]" />
                  <span>{opt.label}</span>
                </label>
              ))}
            </div>
          </div>

          {/* Level */}
          <div className="border-b border-[var(--udemy-border)] pb-5">
            <h3 className="mb-3 text-sm font-bold">Level</h3>
            <div className="space-y-2 text-sm">
              {[
                { val: "", label: "All Levels" },
                { val: "BEG", label: "Beginner" },
                { val: "INT", label: "Intermediate" },
                { val: "ADV", label: "Expert" },
              ].map((opt) => (
                <label key={opt.label} className="flex cursor-pointer items-center gap-2">
                  <input
                    type="radio"
                    name="level"
                    checked={level === opt.val}
                    onChange={() => updateFilter({ level: opt.val })}
                  />
                  <span>{opt.label}</span>
                </label>
              ))}
            </div>
          </div>

          {/* Price */}
          <div className="border-b border-[var(--udemy-border)] pb-5">
            <h3 className="mb-3 text-sm font-bold">Max Price</h3>
            <div className="space-y-2 text-sm">
              {[
                { val: "", label: "Any price" },
                { val: "60", label: "Under $60" },
                { val: "80", label: "Under $80" },
                { val: "100", label: "Under $100" },
              ].map((opt) => (
                <label key={opt.label} className="flex cursor-pointer items-center gap-2">
                  <input
                    type="radio"
                    name="max_price"
                    checked={maxPrice === opt.val}
                    onChange={() => updateFilter({ max_price: opt.val })}
                  />
                  <span>{opt.label}</span>
                </label>
              ))}
            </div>
          </div>

          {/* Category */}
          <div>
            <h3 className="mb-3 text-sm font-bold">Category</h3>
            <div className="space-y-2 text-sm">
              <button
                type="button"
                onClick={() => updateFilter({ category: "" })}
                className={`block text-left ${
                  category === ""
                    ? "font-bold text-[var(--udemy-purple-deep)]"
                    : "text-[var(--udemy-muted)] hover:text-[var(--udemy-black)]"
                }`}
              >
                All Categories
              </button>
              {categories.map((parent) => (
                <div key={parent.id} className="space-y-1">
                  <button
                    type="button"
                    onClick={() => updateFilter({ category: parent.slug })}
                    className={`block text-left ${
                      category === parent.slug
                        ? "font-bold text-[var(--udemy-purple-deep)]"
                        : "font-semibold text-[var(--udemy-black)]"
                    }`}
                  >
                    {parent.name}
                  </button>
                  <div className="ml-3 space-y-1">
                    {parent.children.map((sub) => (
                      <button
                        key={sub.id}
                        type="button"
                        onClick={() => updateFilter({ category: sub.slug })}
                        className={`block text-left text-xs ${
                          category === sub.slug
                            ? "font-bold text-[var(--udemy-purple-deep)]"
                            : "text-[var(--udemy-muted)] hover:text-[var(--udemy-black)]"
                        }`}
                      >
                        {sub.name}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </aside>

        {/* Course Grid */}
        <div className="lg:col-span-9">
          {loading ? (
            <div className="grid gap-6 sm:grid-cols-2 xl:grid-cols-3">
              {Array.from({ length: 6 }).map((_, idx) => (
                <div
                  key={idx}
                  className="h-72 animate-pulse border border-[var(--udemy-border)] bg-[var(--udemy-surface)]"
                />
              ))}
            </div>
          ) : data.items.length === 0 ? (
            <div className="border border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-12 text-center">
              <h3 className="text-lg font-bold text-[var(--udemy-black)]">
                No matching courses found
              </h3>
              <p className="mt-2 text-sm text-[var(--udemy-muted)]">
                Try adjusting your search query or clearing some filters.
              </p>
              <Button
                className="mt-5"
                variant="outline"
                onClick={() => router.push("/courses")}
              >
                Reset filters
              </Button>
            </div>
          ) : (
            <>
              <div className="grid gap-6 sm:grid-cols-2 xl:grid-cols-3">
                {data.items.map((course) => (
                  <CourseCard key={course.id} course={course} showPopover={false} />
                ))}
              </div>

              {data.total_pages > 1 ? (
                <div className="mt-10 flex items-center justify-center gap-3">
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={page <= 1}
                    onClick={() => updateFilter({ page: String(page - 1) })}
                  >
                    Previous
                  </Button>
                  <span className="text-sm font-bold">
                    Page {data.page} of {data.total_pages}
                  </span>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={page >= data.total_pages}
                    onClick={() => updateFilter({ page: String(page + 1) })}
                  >
                    Next
                  </Button>
                </div>
              ) : null}
            </>
          )}
        </div>
      </div>
    </div>
  );
}

export default function CoursesPage() {
  return (
    <Suspense
      fallback={
        <div className="udemy-container py-12 text-sm text-[var(--udemy-muted)]">
          Loading course catalog...
        </div>
      }
    >
      <CoursesContent />
    </Suspense>
  );
}
