import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center px-2 py-0.5 text-xs font-bold tracking-tight",
  {
    variants: {
      variant: {
        bestseller: "bg-[var(--udemy-badge)] text-[#3D3C0A]",
        purple: "bg-[#F3E8FF] text-[var(--udemy-purple-deep)]",
        dark: "bg-[var(--udemy-black)] text-white",
        outline: "border border-[var(--udemy-border)] bg-white text-[var(--udemy-black)]",
        success: "bg-emerald-100 text-emerald-800",
        warning: "bg-amber-100 text-amber-800",
      },
    },
    defaultVariants: {
      variant: "outline",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant, className }))} {...props} />;
}
