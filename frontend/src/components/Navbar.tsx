"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  ChevronDown,
  LogOut,
  Search,
  ShoppingCart,
  User as UserIcon,
} from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { useCart } from "@/contexts/CartContext";
import { apiRequest } from "@/lib/api";
import type { CategoryNode } from "@/lib/types";
import { Button } from "@/components/ui/button";

export function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();
  const { itemCount } = useCart();

  const [categories, setCategories] = useState<CategoryNode[]>([]);
  const [catOpen, setCatOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");

  useEffect(() => {
    apiRequest<CategoryNode[]>("/categories", { skipAuth: true })
      .then(setCategories)
      .catch(() => {});
  }, []);

  if (pathname?.startsWith("/learn")) {
    return null;
  }

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchTerm.trim();
    router.push(q ? `/courses?q=${encodeURIComponent(q)}` : "/courses");
  };

  return (
    <header className="sticky top-0 z-40 border-b border-[var(--udemy-border)] bg-white shadow-sm">
      <div className="udemy-container flex h-[72px] items-center justify-between gap-4">
        <div className="flex items-center gap-5">
          <Link
            href="/"
            className="flex items-center gap-1.5 text-2xl font-extrabold tracking-tight text-[var(--udemy-black)]"
          >
            <span className="inline-block h-6 w-2 bg-[var(--udemy-purple)]" />
            <span>udemy</span>
            <span className="text-xs font-mono uppercase text-[var(--udemy-purple)]">
              LMS
            </span>
          </Link>

          <div
            className="relative hidden md:block"
            onMouseEnter={() => setCatOpen(true)}
            onMouseLeave={() => setCatOpen(false)}
          >
            <button
              type="button"
              onClick={() => setCatOpen((v) => !v)}
              className="flex items-center gap-1 py-2 text-sm font-medium text-[var(--udemy-black)] hover:text-[var(--udemy-purple)]"
            >
              <span>Categories</span>
              <ChevronDown className="h-4 w-4" />
            </button>

            {catOpen && categories.length > 0 ? (
              <div className="absolute left-0 top-full w-72 border border-[var(--udemy-border)] bg-white py-2 shadow-xl">
                {categories.map((parent) => (
                  <div key={parent.id} className="group/cat relative px-4 py-2 hover:bg-[var(--udemy-surface)]">
                    <Link
                      href={`/courses?category=${parent.slug}`}
                      onClick={() => setCatOpen(false)}
                      className="flex items-center justify-between text-sm font-semibold text-[var(--udemy-black)] hover:text-[var(--udemy-purple)]"
                    >
                      <span>{parent.name}</span>
                    </Link>
                    {parent.children.length > 0 ? (
                      <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1">
                        {parent.children.map((sub) => (
                          <Link
                            key={sub.id}
                            href={`/courses?category=${sub.slug}`}
                            onClick={() => setCatOpen(false)}
                            className="text-xs text-[var(--udemy-muted)] hover:text-[var(--udemy-purple)]"
                          >
                            {sub.name}
                          </Link>
                        ))}
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            ) : null}
          </div>
        </div>

        <form onSubmit={handleSearch} className="relative hidden flex-1 max-w-xl sm:block">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--udemy-muted)]" />
          <input
            type="search"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Search for courses, Go, Next.js, AWS, AI..."
            className="h-11 w-full rounded-full border border-[var(--udemy-black)] bg-[var(--udemy-surface)] pl-10 pr-4 text-sm text-[var(--udemy-black)] placeholder:text-[var(--udemy-muted)] focus:bg-white"
          />
        </form>

        <nav className="flex items-center gap-3 sm:gap-4">
          <Link
            href="/courses"
            className="hidden text-sm font-medium text-[var(--udemy-black)] hover:text-[var(--udemy-purple)] lg:inline"
          >
            Browse
          </Link>

          {user?.role === "INSTRUCTOR" ? (
            <Link
              href="/instructor"
              className="text-sm font-semibold text-[var(--udemy-purple-deep)] hover:underline"
            >
              Instructor
            </Link>
          ) : null}

          {user?.role === "ADMIN" ? (
            <Link
              href="/admin"
              className="text-sm font-semibold text-[var(--udemy-purple-deep)] hover:underline"
            >
              Admin
            </Link>
          ) : null}

          {user ? (
            <Link
              href="/my-learning"
              className="hidden text-sm font-medium text-[var(--udemy-black)] hover:text-[var(--udemy-purple)] md:inline"
            >
              My learning
            </Link>
          ) : null}

          <Link
            href="/cart"
            aria-label="Shopping Cart"
            className="relative p-2 text-[var(--udemy-black)] hover:text-[var(--udemy-purple)]"
          >
            <ShoppingCart className="h-5 w-5" />
            {itemCount > 0 ? (
              <span className="absolute -right-0.5 -top-0.5 flex h-5 min-w-5 items-center justify-center rounded-full bg-[var(--udemy-purple)] px-1 text-[11px] font-bold text-white">
                {itemCount}
              </span>
            ) : null}
          </Link>

          {user ? (
            <div className="flex items-center gap-2">
              <Link
                href="/my-learning"
                className="flex items-center gap-2 border border-[var(--udemy-border)] bg-[var(--udemy-surface)] px-2.5 py-1.5 text-xs font-bold text-[var(--udemy-black)]"
              >
                <UserIcon className="h-3.5 w-3.5" />
                <span className="hidden max-w-[110px] truncate md:inline">
                  {user.full_name}
                </span>
              </Link>
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  void logout().then(() => router.push("/"));
                }}
                aria-label="Log out"
              >
                <LogOut className="h-4 w-4" />
              </Button>
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <Link href="/login">
                <Button variant="outline" size="sm">
                  Log in
                </Button>
              </Link>
              <Link href="/register" className="hidden sm:inline-block">
                <Button variant="secondary" size="sm">
                  Sign up
                </Button>
              </Link>
            </div>
          )}
        </nav>
      </div>
    </header>
  );
}
