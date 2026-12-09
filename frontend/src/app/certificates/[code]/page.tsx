"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Award, CheckCircle2, Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { apiRequest } from "@/lib/api";
import type { CertificateVerification } from "@/lib/types";

export default function CertificateVerificationPage() {
  const params = useParams<{ code: string }>();
  const code = params?.code ?? "";

  const [cert, setCert] = useState<CertificateVerification | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!code) return;
    setLoading(true);
    apiRequest<CertificateVerification>(
      `/certificates/${encodeURIComponent(code)}`,
      { skipAuth: true }
    )
      .then(setCert)
      .catch(() => setCert(null))
      .finally(() => setLoading(false));
  }, [code]);

  if (loading) {
    return (
      <div className="udemy-container py-20 text-center text-sm text-[var(--udemy-muted)]">
        Verifying certificate...
      </div>
    );
  }

  if (!cert || !cert.valid) {
    return (
      <div className="udemy-container py-20 text-center">
        <h1 className="text-2xl font-bold text-red-600">Certificate Not Found</h1>
        <p className="mt-2 text-sm text-[var(--udemy-muted)]">
          No certificate matches verification code{" "}
          <code className="font-mono">{code}</code>.
        </p>
        <Link href="/" className="mt-5 inline-block">
          <Button variant="outline">Back Home</Button>
        </Link>
      </div>
    );
  }

  return (
    <div className="udemy-container flex min-h-[70vh] items-center justify-center py-12">
      <div className="w-full max-w-2xl border-2 border-[var(--udemy-black)] bg-white p-8 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--udemy-border)] pb-4">
          <div className="flex items-center gap-2">
            <Award className="h-7 w-7 text-[var(--udemy-purple)]" />
            <span className="text-lg font-extrabold">Verified Certificate</span>
          </div>
          <Badge variant="success">
            <CheckCircle2 className="mr-1 h-3.5 w-3.5" /> AUTHENTIC
          </Badge>
        </div>

        <div className="py-8 text-center">
          <p className="text-xs font-bold uppercase tracking-widest text-[var(--udemy-muted)]">
            Certificate of Completion
          </p>
          <h1 className="mt-3 text-3xl font-extrabold text-[var(--udemy-purple-deep)]">
            {cert.student_name}
          </h1>
          <p className="mt-3 text-sm text-[var(--udemy-muted)]">
            has successfully completed the online course
          </p>
          <h2 className="mt-2 text-xl font-bold text-[var(--udemy-black)]">
            {cert.course_title}
          </h2>
        </div>

        <div className="grid gap-3 border-t border-[var(--udemy-border)] pt-5 text-xs sm:grid-cols-2">
          <div>
            <span className="text-[var(--udemy-muted)]">Verification Code:</span>
            <p className="font-mono font-bold text-[var(--udemy-black)]">
              {cert.verification_code}
            </p>
          </div>
          <div>
            <span className="text-[var(--udemy-muted)]">Issued On:</span>
            <p className="font-bold text-[var(--udemy-black)]">
              {new Date(cert.issued_at).toLocaleDateString()}
            </p>
          </div>
        </div>

        <div className="mt-6 flex flex-wrap gap-3">
          <a href={cert.download_url} target="_blank" rel="noreferrer" className="flex-1">
            <Button size="lg" className="w-full">
              <Download className="mr-2 h-4 w-4" /> Download Signed PDF
            </Button>
          </a>
          <Link href="/courses">
            <Button size="lg" variant="outline">
              Explore Courses
            </Button>
          </Link>
        </div>
      </div>
    </div>
  );
}
