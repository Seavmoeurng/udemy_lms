"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/contexts/AuthContext";
import { ApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const DEMO_ACCOUNTS = [
  {
    label: "Student Demo",
    email: "student1@udemy-clone.local",
    pass: "Learn123!",
    dest: "/my-learning",
  },
  {
    label: "Instructor Demo",
    email: "instructor1@udemy-clone.local",
    pass: "Teach123!",
    dest: "/instructor",
  },
  {
    label: "Admin Demo",
    email: "admin@udemy-clone.local",
    pass: "Admin123!",
    dest: "/admin",
  },
];

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const user = await login(email, password);
      if (user.role === "ADMIN") router.push("/admin");
      else if (user.role === "INSTRUCTOR") router.push("/instructor");
      else router.push("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Sign-in failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const quickLogin = async (demoEmail: string, demoPass: string, dest: string) => {
    setEmail(demoEmail);
    setPassword(demoPass);
    setSubmitting(true);
    setError(null);
    try {
      await login(demoEmail, demoPass);
      router.push(dest);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Sign-in failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="udemy-container flex min-h-[75vh] items-center justify-center py-12">
      <div className="w-full max-w-md border border-[var(--udemy-border)] bg-white p-8 shadow-sm">
        <h1 className="text-2xl font-extrabold text-[var(--udemy-black)]">
          Log in to your Udemy LMS account
        </h1>
        <p className="mt-1 text-sm text-[var(--udemy-muted)]">
          Access your courses, instructor studio, or admin console.
        </p>

        {error ? (
          <div className="mt-4 border border-red-300 bg-red-50 p-3 text-sm text-red-700">
            {error}
          </div>
        ) : null}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label className="mb-1 block text-xs font-bold uppercase text-[var(--udemy-black)]">
              Email
            </label>
            <Input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-bold uppercase text-[var(--udemy-black)]">
              Password
            </label>
            <Input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
            />
          </div>
          <Button type="submit" className="w-full" disabled={submitting}>
            {submitting ? "Signing in..." : "Log in"}
          </Button>
        </form>

        <div className="mt-6 border-t border-[var(--udemy-border)] pt-5">
          <p className="mb-3 text-xs font-bold uppercase tracking-wide text-[var(--udemy-muted)]">
            One-Click Sandbox Accounts
          </p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            {DEMO_ACCOUNTS.map((acc) => (
              <Button
                key={acc.email}
                type="button"
                variant="outline"
                size="sm"
                disabled={submitting}
                onClick={() => void quickLogin(acc.email, acc.pass, acc.dest)}
              >
                {acc.label}
              </Button>
            ))}
          </div>
        </div>

        <p className="mt-6 text-center text-sm text-[var(--udemy-muted)]">
          Don&apos;t have an account?{" "}
          <Link
            href="/register"
            className="font-bold text-[var(--udemy-purple-deep)] underline"
          >
            Sign up
          </Link>
        </p>
      </div>
    </div>
  );
}
