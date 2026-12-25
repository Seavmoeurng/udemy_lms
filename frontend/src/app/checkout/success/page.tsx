"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { AlertCircle, CheckCircle2, Clock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/contexts/AuthContext";
import { useCart } from "@/contexts/CartContext";
import { apiRequest } from "@/lib/api";
import type { OrderResponse } from "@/lib/types";
import { formatPrice } from "@/lib/utils";

const POLL_INTERVAL_MS = 2000;
const MAX_POLLS = 30;

type Phase = "checking" | "paid" | "unconfirmed" | "refunded" | "not_found" | "error";

function Shell({
  icon,
  title,
  text,
  children,
}: {
  icon: React.ReactNode;
  title: string;
  text: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="udemy-container flex min-h-[65vh] items-center justify-center py-12">
      <div className="w-full max-w-xl border border-[var(--udemy-border)] bg-white p-8 text-center shadow-sm">
        <div className="flex justify-center">{icon}</div>
        <h1 className="mt-4 text-2xl font-extrabold text-[var(--udemy-black)]">{title}</h1>
        <p className="mt-2 text-sm text-[var(--udemy-muted)]" role="status">
          {text}
        </p>
        {children}
      </div>
    </div>
  );
}

function CheckoutSuccess() {
  const orderId = useSearchParams().get("order_id");
  const { user, loading: authLoading } = useAuth();
  const { refreshCart } = useCart();
  const [phase, setPhase] = useState<Phase>("checking");
  const [order, setOrder] = useState<OrderResponse | null>(null);
  const [attempt, setAttempt] = useState(0);

  // Stripe can redirect here before its webhook arrives, so wait for the order to be paid.
  // The URL alone proves nothing: only the order's own status counts.
  useEffect(() => {
    if (!user) return;
    if (!orderId) {
      setPhase("not_found");
      return;
    }
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let polls = 0;
    setPhase("checking");

    const check = async () => {
      let next: Phase = "checking";
      try {
        const orders = await apiRequest<OrderResponse[]>("/orders");
        if (cancelled) return;
        const found = orders.find((o) => o.id === orderId);
        setOrder(found ?? null);
        if (!found) next = "not_found";
        else if (found.status === "PAID") next = "paid";
        else if (found.status === "REFUND") next = "refunded";
        else if (polls >= MAX_POLLS) next = "unconfirmed";
      } catch {
        if (cancelled) return;
        if (polls >= MAX_POLLS) next = "error";
      }
      polls += 1;
      setPhase(next);
      if (next === "checking") timer = setTimeout(() => void check(), POLL_INTERVAL_MS);
    };
    void check();

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [user, orderId, attempt]);

  useEffect(() => {
    if (phase === "paid") void refreshCart();
  }, [phase, refreshCart]);

  const clock = <Clock className="h-14 w-14 text-amber-500" />;
  const alert = <AlertCircle className="h-14 w-14 text-red-600" />;

  if (authLoading) {
    return <Shell icon={clock} title="Loading your order..." text="One moment, please." />;
  }

  if (!user) {
    return (
      <Shell icon={clock} title="Sign in to see your order" text="Use the account you paid with.">
        <Link href="/login" className="mt-6 inline-block">
          <Button size="lg">Log in</Button>
        </Link>
      </Shell>
    );
  }

  if (phase === "checking") {
    return (
      <Shell
        icon={clock}
        title="Confirming your payment..."
        text="This usually takes a few seconds. You can leave this page open."
      />
    );
  }

  if (phase === "not_found") {
    return (
      <Shell
        icon={alert}
        title="Order not found"
        text="This order does not exist or belongs to another account."
      >
        <Link href="/my-learning" className="mt-6 inline-block">
          <Button size="lg">Go to My Learning</Button>
        </Link>
      </Shell>
    );
  }

  if (phase === "unconfirmed" || phase === "error") {
    return (
      <Shell
        icon={clock}
        title={phase === "error" ? "Could not check your order" : "Payment not confirmed yet"}
        text="If you completed the payment, your courses will unlock once it is confirmed. Please do not pay again."
      >
        <Button size="lg" className="mt-6" onClick={() => setAttempt((n) => n + 1)}>
          Check again
        </Button>
      </Shell>
    );
  }

  if (phase === "refunded") {
    return (
      <Shell icon={alert} title="This order was refunded" text="Contact support if this is unexpected.">
        <Link href="/courses" className="mt-6 inline-block">
          <Button size="lg">Browse courses</Button>
        </Link>
      </Shell>
    );
  }

  return (
    <Shell
      icon={<CheckCircle2 className="h-14 w-14 text-emerald-600" />}
      title="Payment successful!"
      text="Your courses are being added to My Learning. This can take a few seconds."
    >
      {order ? (
        <div className="mt-5 border border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-4 text-left text-xs">
          <p className="break-all font-mono">Order ID: {order.id}</p>
          <ul className="mt-2 space-y-1">
            {order.items.map((item) => (
              <li key={item.id} className="flex justify-between gap-4">
                <span>{item.course_title}</span>
                <span className="font-mono">{formatPrice(item.unit_price)}</span>
              </li>
            ))}
          </ul>
          <p className="mt-2 flex justify-between border-t border-[var(--udemy-border)] pt-2 font-bold">
            <span>Total paid</span>
            <span>{formatPrice(order.total_amount)}</span>
          </p>
        </div>
      ) : null}
      <div className="mt-6 flex flex-wrap justify-center gap-3">
        <Link href="/my-learning">
          <Button size="lg">Go to My Learning</Button>
        </Link>
        <Link href="/courses">
          <Button size="lg" variant="outline">
            Browse more courses
          </Button>
        </Link>
      </div>
    </Shell>
  );
}

export default function CheckoutSuccessPage() {
  return (
    <Suspense fallback={null}>
      <CheckoutSuccess />
    </Suspense>
  );
}
