"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

export function Tabs({
  tabs,
  active,
  onChange,
  className,
  dark = false,
}: {
  tabs: { key: string; label: string }[];
  active: string;
  onChange: (key: string) => void;
  className?: string;
  dark?: boolean;
}) {
  return (
    <div
      className={cn(
        "flex flex-wrap gap-6 border-b",
        dark ? "border-[#3E4143]" : "border-[var(--udemy-border)]",
        className
      )}
    >
      {tabs.map((tab) => {
        const isActive = tab.key === active;
        return (
          <button
            key={tab.key}
            type="button"
            onClick={() => onChange(tab.key)}
            className={cn(
              "border-b-2 pb-3 text-sm font-bold transition-colors",
              isActive
                ? dark
                  ? "border-white text-white"
                  : "border-[var(--udemy-black)] text-[var(--udemy-black)]"
                : dark
                  ? "border-transparent text-neutral-400 hover:text-white"
                  : "border-transparent text-[var(--udemy-muted)] hover:text-[var(--udemy-black)]"
            )}
          >
            {tab.label}
          </button>
        );
      })}
    </div>
  );
}
