"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

export function Progress({
  value = 0,
  className,
}: {
  value: number;
  className?: string;
}) {
  const clamped = Math.max(0, Math.min(100, value));
  return (
    <div
      className={cn(
        "h-2 w-full overflow-hidden bg-[var(--udemy-border)]",
        className
      )}
    >
      <div
        className="h-full bg-[var(--udemy-purple)] transition-all duration-300"
        style={{ width: `${clamped}%` }}
      />
    </div>
  );
}
