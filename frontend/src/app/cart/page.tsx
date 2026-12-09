"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ShoppingBag, Tag, Trash2 } from "lucide-react";
import { CourseThumbnail } from "@/components/CourseThumbnail";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/contexts/AuthContext";
import { useCart } from "@/contexts/CartContext";
import { ApiError } from "@/lib/api";
import { formatPrice } from "@/lib/utils";

export default function CartPage() {
  const router = useRouter();
  const { user } = useAuth();
  const { cart, removeFromCart, applyCoupon } = useCart();

  const [couponInput, setCouponInput] = useState("");
  const [couponMsg, setCouponMsg] = useState<string | null>(null);
  const [couponErr, setCouponErr] = useState<string | null>(null);
  const [applying, setApplying] = useState(false);

  const handleApplyCoupon = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!couponInput.trim()) return;
    setApplying(true);
    setCouponErr(null);
    setCouponMsg(null);
    try {
      const res = await applyCoupon(couponInput.trim());
      setCouponMsg(
        `Applied ${res.code} (${res.discount_pct}% off • ${
          res.is_instructor_referral ? "97% Instructor Referral" : "37% Organic"
        } split)`
      );
      setCouponInput("");
    } catch (err) {
      setCouponErr(err instanceof ApiError ? err.detail : "Invalid coupon code.");
    } finally {
      setApplying(false);
    }
  };

  return (
    <div className="udemy-container py-10">
      <h1 className="text-3xl font-extrabold text-[var(--udemy-black)]">
        Shopping Cart
      </h1>
      <p className="mt-1 text-sm font-bold text-[var(--udemy-muted)]">
        {cart.items.length} {cart.items.length === 1 ? "Course" : "Courses"} in Cart
      </p>

      {cart.items.length === 0 ? (
        <div className="mt-8 border border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-12 text-center">
          <ShoppingBag className="mx-auto h-12 w-12 text-[var(--udemy-muted)]" />
          <p className="mt-4 text-base font-bold">
            Your cart is empty. Keep shopping to find a course!
          </p>
          <Link href="/courses" className="mt-5 inline-block">
            <Button>Keep shopping</Button>
          </Link>
        </div>
      ) : (
        <div className="mt-8 grid gap-8 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-8">
            {cart.items.map((item) => (
              <div
                key={item.course_id}
                className="flex flex-col justify-between gap-4 border border-[var(--udemy-border)] bg-white p-4 sm:flex-row sm:items-center"
              >
                <div className="flex items-start gap-4">
                  <CourseThumbnail
                    src={item.thumbnail_url}
                    title={item.course_title}
                    className="h-20 w-32 shrink-0 border border-[var(--udemy-border)]"
                  />
                  <div>
                    <h3 className="font-bold text-[var(--udemy-black)]">
                      {item.course_title}
                    </h3>
                    {item.coupon_code ? (
                      <div className="mt-1.5 flex items-center gap-2">
                        <Badge variant="purple">{item.coupon_code}</Badge>
                        <span className="text-xs text-[var(--udemy-muted)]">
                          Instructor Share: {item.instructor_share_pct}%
                        </span>
                      </div>
                    ) : null}
                  </div>
                </div>

                <div className="flex items-center justify-between gap-6 sm:justify-end">
                  <div className="text-right">
                    <p className="text-base font-extrabold text-[var(--udemy-purple-deep)]">
                      {user ? formatPrice(item.final_price) : "Sign in for price"}
                    </p>
                    {item.discount_amount > 0 ? (
                      <p className="text-xs text-[var(--udemy-muted)] line-through">
                        {formatPrice(item.original_price)}
                      </p>
                    ) : null}
                  </div>

                  <button
                    type="button"
                    onClick={() => void removeFromCart(item.course_id)}
                    aria-label="Remove item"
                    className="p-2 text-[var(--udemy-muted)] hover:text-red-600"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="lg:col-span-4">
            <div className="border border-[var(--udemy-border)] bg-white p-6">
              <p className="text-sm font-bold text-[var(--udemy-muted)]">Total:</p>
              <p className="mt-1 text-3xl font-extrabold text-[var(--udemy-black)]">
                {formatPrice(cart.total)}
              </p>

              {cart.discount_total > 0 ? (
                <div className="mt-2 space-y-1 text-xs text-[var(--udemy-muted)]">
                  <p>Original price: {formatPrice(cart.subtotal)}</p>
                  <p className="font-bold text-emerald-700">
                    Discount ({cart.coupon_code}): -{formatPrice(cart.discount_total)}
                  </p>
                </div>
              ) : null}

              <Button
                size="lg"
                className="mt-5 w-full"
                onClick={() => router.push(user ? "/checkout" : "/login")}
              >
                {user ? "Checkout" : "Log in to Checkout"}
              </Button>

              {user?.role === "STUDENT" ? (
                <div className="mt-6 border-t border-[var(--udemy-border)] pt-5">
                  <p className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase text-[var(--udemy-black)]">
                    <Tag className="h-3.5 w-3.5" /> Promotions
                  </p>
                  <form onSubmit={handleApplyCoupon} className="flex gap-2">
                    <Input
                      value={couponInput}
                      onChange={(e) => setCouponInput(e.target.value.toUpperCase())}
                      placeholder="WELCOME50 or INSTRUCTOR97"
                      className="h-10 font-mono text-xs uppercase"
                    />
                    <Button
                      type="submit"
                      size="sm"
                      variant="secondary"
                      disabled={applying}
                      className="h-10 px-4"
                    >
                      Apply
                    </Button>
                  </form>
                  {couponMsg ? (
                    <p className="mt-2 text-xs font-semibold text-emerald-700">
                      {couponMsg}
                    </p>
                  ) : null}
                  {couponErr ? (
                    <p className="mt-2 text-xs font-semibold text-red-600">
                      {couponErr}
                    </p>
                  ) : null}
                  <div className="mt-3 flex flex-wrap gap-2">
                    {["WELCOME50", "INSTRUCTOR97"].map((code) => (
                      <button
                        key={code}
                        type="button"
                        onClick={() => setCouponInput(code)}
                        className="border border-dashed border-[var(--udemy-border)] px-2 py-0.5 font-mono text-[11px] text-[var(--udemy-muted)] hover:border-[var(--udemy-purple)] hover:text-[var(--udemy-purple)]"
                      >
                        {code}
                      </button>
                    ))}
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
