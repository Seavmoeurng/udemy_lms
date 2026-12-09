"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export function Footer() {
  const pathname = usePathname();
  if (pathname?.startsWith("/learn")) {
    return null;
  }

  return (
    <footer className="mt-20 bg-[var(--udemy-black)] py-12 text-white">
      <div className="udemy-container">
        <div className="grid gap-8 border-b border-[#3E4143] pb-10 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <h4 className="mb-3 text-sm font-bold">Platform</h4>
            <ul className="space-y-2 text-xs text-neutral-300">
              <li>
                <Link href="/courses" className="hover:underline">
                  Explore Courses
                </Link>
              </li>
              <li>
                <Link href="/my-learning" className="hover:underline">
                  My Learning
                </Link>
              </li>
              <li>
                <Link href="/cart" className="hover:underline">
                  Shopping Cart
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <h4 className="mb-3 text-sm font-bold">Teaching &amp; Moderation</h4>
            <ul className="space-y-2 text-xs text-neutral-300">
              <li>
                <Link href="/instructor" className="hover:underline">
                  Instructor Studio
                </Link>
              </li>
              <li>
                <Link href="/admin" className="hover:underline">
                  Admin Moderation
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <h4 className="mb-3 text-sm font-bold">Microservices Stack</h4>
            <ul className="space-y-2 font-mono text-xs text-neutral-400">
              <li>Gateway: :8000 (Nginx)</li>
              <li>Identity &amp; Catalog: :8001 / :8002</li>
              <li>Orders &amp; Learning: :8003 / :8004</li>
              <li>Media Worker: :8005 gRPC / :8006 HTTP</li>
            </ul>
          </div>

          <div>
            <h4 className="mb-3 text-sm font-bold">Sandbox Coupons</h4>
            <p className="text-xs text-neutral-300">
              Use <code className="font-mono text-[var(--udemy-badge)]">WELCOME50</code> (50% off, 37% share) or{" "}
              <code className="font-mono text-[var(--udemy-badge)]">INSTRUCTOR97</code> (30% off, 97% referral share).
            </p>
          </div>
        </div>

        <div className="mt-8 flex flex-wrap items-center justify-between gap-4 text-xs text-neutral-400">
          <div className="flex items-center gap-2 text-base font-extrabold text-white">
            <span className="inline-block h-5 w-1.5 bg-[var(--udemy-purple)]" />
            <span>udemy LMS</span>
          </div>
          <span>© {new Date().getFullYear()} Udemy-Class Distributed LMS Platform</span>
        </div>
      </div>
    </footer>
  );
}
