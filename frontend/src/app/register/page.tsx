"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/contexts/AuthContext";
import { ApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export default function RegisterPage() {
  const router = useRouter();
  const { register } = useAuth();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"STUDENT" | "INSTRUCTOR">("STUDENT");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const user = await register({
        full_name: fullName,
        email,
        password,
        role,
      });
      router.push(user.role === "INSTRUCTOR" ? "/instructor" : "/");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Registration failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="udemy-container flex min-h-[75vh] items-center justify-center py-12">
      <div className="w-full max-w-md border border-[var(--udemy-border)] bg-white p-8 shadow-sm">
        <h1 className="text-2xl font-extrabold text-[var(--udemy-black)]">
          Sign up and start learning
        </h1>
        <p className="mt-1 text-sm text-[var(--udemy-muted)]">
          Create a student or instructor account.
        </p>

        {error ? (
          <div className="mt-4 border border-red-300 bg-red-50 p-3 text-sm text-red-700">
            {error}
          </div>
        ) : null}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label className="mb-1 block text-xs font-bold uppercase text-[var(--udemy-black)]">
              Full Name
            </label>
            <Input
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Jane Doe"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-bold uppercase text-[var(--udemy-black)]">
              Email
            </label>
            <Input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="jane@example.com"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-bold uppercase text-[var(--udemy-black)]">
              Password (min 8 characters)
            </label>
            <Input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase text-[var(--udemy-black)]">
              Account Type
            </label>
            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => setRole("STUDENT")}
                className={`border px-3 py-2.5 text-sm font-bold ${
                  role === "STUDENT"
                    ? "border-[var(--udemy-purple)] bg-[#F3E8FF] text-[var(--udemy-purple-deep)]"
                    : "border-[var(--udemy-border)] bg-white text-[var(--udemy-black)]"
                }`}
              >
                Student
              </button>
              <button
                type="button"
                onClick={() => setRole("INSTRUCTOR")}
                className={`border px-3 py-2.5 text-sm font-bold ${
                  role === "INSTRUCTOR"
                    ? "border-[var(--udemy-purple)] bg-[#F3E8FF] text-[var(--udemy-purple-deep)]"
                    : "border-[var(--udemy-border)] bg-white text-[var(--udemy-black)]"
                }`}
              >
                Instructor
              </button>
            </div>
          </div>

          <Button type="submit" className="w-full" disabled={submitting}>
            {submitting ? "Creating account..." : "Sign up"}
          </Button>
        </form>

        <p className="mt-6 text-center text-sm text-[var(--udemy-muted)]">
          Already have an account?{" "}
          <Link
            href="/login"
            className="font-bold text-[var(--udemy-purple-deep)] underline"
          >
            Log in
          </Link>
        </p>
      </div>
    </div>
  );
}
