"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";
import type { CartResponse, CouponValidateResponse } from "@/lib/types";

const EMPTY_CART: CartResponse = {
  items: [],
  subtotal: 0,
  discount_total: 0,
  total: 0,
  coupon_code: null,
  currency: "USD",
};

const GUEST_CART_KEY = "udemy_guest_cart_ids";

interface CartContextValue {
  cart: CartResponse;
  itemCount: number;
  loading: boolean;
  refreshCart: () => Promise<void>;
  addToCart: (courseId: string) => Promise<void>;
  removeFromCart: (courseId: string) => Promise<void>;
  applyCoupon: (code: string) => Promise<CouponValidateResponse>;
}

const CartContext = createContext<CartContextValue | undefined>(undefined);

function getGuestIds(): string[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(GUEST_CART_KEY);
    return raw ? (JSON.parse(raw) as string[]) : [];
  } catch {
    return [];
  }
}

function setGuestIds(ids: string[]): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(GUEST_CART_KEY, JSON.stringify(ids));
}

export function CartProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const [cart, setCart] = useState<CartResponse>(EMPTY_CART);
  const [loading, setLoading] = useState(false);

  const refreshCart = useCallback(async () => {
    if (!user || user.role !== "STUDENT") {
      const guestIds = getGuestIds();
      setCart({
        ...EMPTY_CART,
        items: guestIds.map((id) => ({
          course_id: id,
          course_title: "Saved Course",
          original_price: 0,
          discount_amount: 0,
          final_price: 0,
          coupon_code: null,
          instructor_share_pct: 37,
          thumbnail_url: null,
        })),
      });
      return;
    }

    setLoading(true);
    try {
      const guestIds = getGuestIds();
      if (guestIds.length > 0) {
        for (const cid of guestIds) {
          try {
            await apiRequest<CartResponse>("/cart/items", {
              method: "POST",
              body: JSON.stringify({ course_id: cid }),
            });
          } catch {
            // skip invalid course ids
          }
        }
        setGuestIds([]);
      }
      const data = await apiRequest<CartResponse>("/cart");
      setCart(data);
    } catch {
      setCart(EMPTY_CART);
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    void refreshCart();
  }, [refreshCart]);

  const addToCart = useCallback(
    async (courseId: string) => {
      if (!user) {
        const ids = Array.from(new Set([...getGuestIds(), courseId]));
        setGuestIds(ids);
        await refreshCart();
        return;
      }
      if (user.role !== "STUDENT") {
        throw new Error("Please sign in with a Student account to purchase courses.");
      }
      const updated = await apiRequest<CartResponse>("/cart/items", {
        method: "POST",
        body: JSON.stringify({ course_id: courseId }),
      });
      setCart(updated);
    },
    [user, refreshCart]
  );

  const removeFromCart = useCallback(
    async (courseId: string) => {
      if (!user) {
        const ids = getGuestIds().filter((id) => id !== courseId);
        setGuestIds(ids);
        await refreshCart();
        return;
      }
      const updated = await apiRequest<CartResponse>(`/cart/items/${courseId}`, {
        method: "DELETE",
      });
      setCart(updated);
    },
    [user, refreshCart]
  );

  const applyCoupon = useCallback(async (code: string): Promise<CouponValidateResponse> => {
    const res = await apiRequest<CouponValidateResponse>("/coupons/validate", {
      method: "POST",
      body: JSON.stringify({ code }),
    });
    setCart(res.cart);
    return res;
  }, []);

  return (
    <CartContext.Provider
      value={{
        cart,
        itemCount: cart.items.length,
        loading,
        refreshCart,
        addToCart,
        removeFromCart,
        applyCoupon,
      }}
    >
      {children}
    </CartContext.Provider>
  );
}

export function useCart(): CartContextValue {
  const ctx = useContext(CartContext);
  if (!ctx) {
    throw new Error("useCart must be used inside CartProvider");
  }
  return ctx;
}
