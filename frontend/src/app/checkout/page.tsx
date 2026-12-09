"use client";

import React, { useState } from "react";
import Link from "next/link";
import { CheckCircle2, CreditCard, Lock, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { useAuth } from "@/contexts/AuthContext";
import { useCart } from "@/contexts/CartContext";
import { ApiError, apiRequest } from "@/lib/api";
import type { CheckoutResponse, PaymentCompletionResponse } from "@/lib/types";
import { formatPrice } from "@/lib/utils";

export default function CheckoutPage() {
  const { user } = useAuth();
  const { cart, refreshCart } = useCart();

  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [completed, setCompleted] = useState<PaymentCompletionResponse | null>(null);

  if (!user) {
    return (
      <div className="udemy-container py-16 text-center">
        <h1 className="text-2xl font-bold">Sign in required</h1>
        <p className="mt-2 text-sm text-[var(--udemy-muted)]">
          Please log in with a Student account to complete checkout.
        </p>
        <Link href="/login" className="mt-5 inline-block">
          <Button>Log in</Button>
        </Link>
      </div>
    );
  }

  if (completed) {
    return (
      <div className="udemy-container flex min-h-[65vh] items-center justify-center py-12">
        <div className="w-full max-w-xl border border-[var(--udemy-border)] bg-white p-8 text-center shadow-sm">
          <CheckCircle2 className="mx-auto h-14 w-14 text-emerald-600" />
          <h1 className="mt-4 text-2xl font-extrabold text-[var(--udemy-black)]">
            Order Paid &amp; Courses Unlocked!
          </h1>
          <p className="mt-2 text-sm text-[var(--udemy-muted)]">
            {completed.message} Your enrollments are being provisioned automatically via RabbitMQ.
          </p>
          <div className="mt-5 border border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-4 text-left text-xs">
            <p className="font-mono">Order ID: {completed.order.id}</p>
            <p className="mt-1 font-bold">
              Total Paid: {formatPrice(completed.order.total_amount)}
            </p>
            <ul className="mt-2 space-y-1">
              {completed.order.items.map((item) => (
                <li key={item.id} className="flex justify-between">
                  <span>{item.course_title}</span>
                  <span className="font-mono">
                    {formatPrice(item.unit_price)} (Share {item.instructor_share_pct}%)
                  </span>
                </li>
              ))}
            </ul>
          </div>
          <div className="mt-6 flex justify-center gap-3">
            <Link href="/my-learning">
              <Button size="lg">Go to My Learning</Button>
            </Link>
            <Link href="/courses">
              <Button size="lg" variant="outline">
                Browse more courses
              </Button>
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const handleCheckout = async (mode: "sandbox" | "stripe") => {
    setProcessing(true);
    setError(null);
    try {
      const checkoutRes = await apiRequest<CheckoutResponse>("/orders/checkout", {
        method: "POST",
        body: JSON.stringify({ coupon_code: cart.coupon_code }),
      });

      if (mode === "stripe" && checkoutRes.stripe_checkout_url) {
        window.location.href = checkoutRes.stripe_checkout_url;
        return;
      }

      const paidRes = await apiRequest<PaymentCompletionResponse>(
        `/orders/${checkoutRes.order.id}/mock-pay`,
        { method: "POST", body: JSON.stringify({}) }
      );
      await refreshCart();
      setCompleted(paidRes);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Checkout failed.");
    } finally {
      setProcessing(false);
    }
  };

  return (
    <div className="udemy-container py-10">
      <h1 className="text-3xl font-extrabold text-[var(--udemy-black)]">Checkout</h1>

      {error ? (
        <div className="mt-4 border border-red-300 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      ) : null}

      {cart.items.length === 0 ? (
        <div className="mt-8 border border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-10 text-center">
          <p className="font-bold">Your cart is empty.</p>
          <Link href="/courses" className="mt-4 inline-block">
            <Button>Browse courses</Button>
          </Link>
        </div>
      ) : (
        <div className="mt-8 grid gap-8 lg:grid-cols-12">
          <div className="space-y-6 lg:col-span-7">
            <div className="border border-[var(--udemy-border)] bg-white p-6">
              <h2 className="flex items-center gap-2 text-lg font-bold">
                <CreditCard className="h-5 w-5" /> Payment Method
              </h2>
              <p className="mt-2 text-sm text-[var(--udemy-muted)]">
                Complete your purchase in 1 click using the local Sandbox Payment simulator or Stripe Checkout.
              </p>

              <div className="mt-5 space-y-3">
                <Button
                  size="lg"
                  className="w-full"
                  disabled={processing}
                  onClick={() => void handleCheckout("sandbox")}
                >
                  {processing
                    ? "Processing payment..."
                    : `1-Click Sandbox Instant Pay (${formatPrice(cart.total)})`}
                </Button>
                <Button
                  size="lg"
                  variant="outline"
                  className="w-full"
                  disabled={processing}
                  onClick={() => void handleCheckout("stripe")}
                >
                  Stripe Checkout (Falls back to Sandbox if unconfigured)
                </Button>
              </div>
            </div>

            <div className="border border-[var(--udemy-border)] bg-white p-6">
              <h2 className="text-lg font-bold">Order Details</h2>
              <ul className="mt-4 divide-y divide-[var(--udemy-border)]">
                {cart.items.map((item) => (
                  <li
                    key={item.course_id}
                    className="flex items-center justify-between py-3 text-sm"
                  >
                    <div>
                      <p className="font-bold">{item.course_title}</p>
                      <div className="mt-1 flex items-center gap-2">
                        {item.coupon_code ? (
                          <Badge variant="purple">{item.coupon_code}</Badge>
                        ) : null}
                        <span className="text-xs text-[var(--udemy-muted)]">
                          Revenue Split: {item.instructor_share_pct}% Instructor
                        </span>
                      </div>
                    </div>
                    <span className="font-bold">{formatPrice(item.final_price)}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <div className="lg:col-span-5">
            <div className="border border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-6">
              <h2 className="text-lg font-bold">Summary</h2>
              <div className="mt-4 space-y-2 text-sm">
                <div className="flex justify-between">
                  <span>Original Price:</span>
                  <span>{formatPrice(cart.subtotal)}</span>
                </div>
                {cart.discount_total > 0 ? (
                  <div className="flex justify-between text-emerald-700">
                    <span>Coupon Discount ({cart.coupon_code}):</span>
                    <span>-{formatPrice(cart.discount_total)}</span>
                  </div>
                ) : null}
                <div className="flex justify-between border-t border-[var(--udemy-border)] pt-3 text-lg font-extrabold">
                  <span>Total:</span>
                  <span>{formatPrice(cart.total)}</span>
                </div>
              </div>

              <div className="mt-5 flex items-center gap-2 text-xs text-[var(--udemy-muted)]">
                <Lock className="h-4 w-4" />
                <span>Encrypted transaction •</span>
                <ShieldCheck className="h-4 w-4" />
                <span>30-day guarantee</span>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
