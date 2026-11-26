import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import type { AuthUser, CartItem, ModelType, Product } from "../types";

interface ToastItem {
  id: string;
  title: string;
  subtitle?: string;
  tone?: "info" | "success" | "error";
}

interface AppContextValue {
  user: AuthUser | null;
  activeUserId: string;
  sessionId: string;
  selectedModel: ModelType;
  setSelectedModel: (m: ModelType) => void;
  setActiveUserIdOverride: (uid: string | null) => void;
  darkMode: boolean;
  toggleDarkMode: () => void;
  cart: CartItem[];
  wishlist: Product[];
  recentViewed: Product[];
  cartOpen: boolean;
  setCartOpen: (open: boolean) => void;
  wishlistOpen: boolean;
  setWishlistOpen: (open: boolean) => void;
  setAuthUser: (u: AuthUser | null) => void;
  signOut: () => Promise<void>;
  addToCart: (product: Product, fromRec?: boolean) => void;
  removeFromCart: (productId: string) => void;
  updateCartQty: (productId: string, qty: number) => void;
  clearCart: () => void;
  toggleWishlist: (product: Product) => void;
  trackView: (product: Product, fromRec?: boolean) => void;
  toasts: ToastItem[];
  pushToast: (title: string, subtitle?: string, tone?: "info" | "success" | "error") => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export const AppProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const queryClient = useQueryClient();

  const [user, setUser] = useState<AuthUser | null>(() => {
    const raw = localStorage.getItem("aura_user");
    return raw ? (JSON.parse(raw) as AuthUser) : null;
  });
  const [userOverride, setUserOverride] = useState<string | null>(null);
  const [sessionId] = useState<string>(() => {
    const existing = sessionStorage.getItem("aura_sid");
    if (existing) return existing;
    const created = `SES_${Math.random().toString(36).slice(2, 10).toUpperCase()}`;
    sessionStorage.setItem("aura_sid", created);
    return created;
  });
  const [guestId] = useState<string>(() => {
    const existing = localStorage.getItem("aura_guest_id");
    if (existing) return existing;
    const created = `GUEST_${Math.random().toString(36).slice(2, 8).toUpperCase()}`;
    localStorage.setItem("aura_guest_id", created);
    return created;
  });

  const activeUserId = userOverride || user?.user_id || guestId;

  const [selectedModel, setSelectedModel] = useState<ModelType>("hybrid");
  const [darkMode, setDarkMode] = useState<boolean>(() => localStorage.getItem("aura_theme") === "dark");
  const [cart, setCart] = useState<CartItem[]>(() => {
    const raw = localStorage.getItem("aura_cart");
    return raw ? (JSON.parse(raw) as CartItem[]) : [];
  });
  const [wishlist, setWishlist] = useState<Product[]>(() => {
    const raw = localStorage.getItem("aura_wishlist");
    return raw ? (JSON.parse(raw) as Product[]) : [];
  });
  const [recentViewed, setRecentViewed] = useState<Product[]>([]);
  const [cartOpen, setCartOpen] = useState(false);
  const [wishlistOpen, setWishlistOpen] = useState(false);
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode);
    localStorage.setItem("aura_theme", darkMode ? "dark" : "light");
  }, [darkMode]);

  useEffect(() => {
    localStorage.setItem("aura_cart", JSON.stringify(cart));
  }, [cart]);

  useEffect(() => {
    localStorage.setItem("aura_wishlist", JSON.stringify(wishlist));
  }, [wishlist]);

  const pushToast = useCallback(
    (title: string, subtitle?: string, tone: "info" | "success" | "error" = "info") => {
      const id = `${Date.now()}_${Math.random()}`;
      setToasts((prev) => [...prev.slice(-3), { id, title, subtitle, tone }]);
      setTimeout(() => {
        setToasts((prev) => prev.filter((t) => t.id !== id));
      }, 3200);
    },
    []
  );

  const setAuthUser = useCallback((u: AuthUser | null) => {
    setUser(u);
    setUserOverride(null);
    if (u) localStorage.setItem("aura_user", JSON.stringify(u));
    else localStorage.removeItem("aura_user");
  }, []);

  const signOut = useCallback(async () => {
    if (user) {
      await api.signout(user.user_id).catch(() => {});
      pushToast("Signed out", "Come back soon!", "info");
    }
    setAuthUser(null);
    queryClient.invalidateQueries({ queryKey: ["recommend"] });
  }, [user, setAuthUser, pushToast, queryClient]);

  const fireInteraction = useCallback(
    (
      productId: string,
      eventType: "view" | "click" | "add-to-cart" | "remove-from-cart" | "wishlist" | "purchase",
      fromRec = false
    ) => {
      api
        .logInteraction({
          user_id: activeUserId,
          product_id: productId,
          event_type: eventType,
          session_id: sessionId,
          from_recommendation: fromRec,
          model_used: selectedModel,
        })
        .then(() => {
          queryClient.invalidateQueries({ queryKey: ["recommend"] });
          queryClient.invalidateQueries({ queryKey: ["activity-feed"] });
        })
        .catch(() => {});
    },
    [activeUserId, sessionId, selectedModel, queryClient]
  );

  const addToCart = useCallback(
    (product: Product, fromRec = false) => {
      if (!product.in_stock) {
        pushToast("Out of stock", `${product.title.slice(0, 32)} is currently unavailable`, "error");
        return;
      }
      setCart((prev) => {
        const idx = prev.findIndex((c) => c.product.product_id === product.product_id);
        if (idx >= 0) {
          const copy = [...prev];
          copy[idx] = { ...copy[idx], quantity: copy[idx].quantity + 1 };
          return copy;
        }
        return [...prev, { product, quantity: 1 }];
      });
      fireInteraction(product.product_id, "add-to-cart", fromRec);
      pushToast("Added to Bag", product.title.slice(0, 38), "success");
    },
    [fireInteraction, pushToast]
  );

  const removeFromCart = useCallback(
    (productId: string) => {
      setCart((prev) => prev.filter((c) => c.product.product_id !== productId));
      fireInteraction(productId, "remove-from-cart");
    },
    [fireInteraction]
  );

  const updateCartQty = useCallback((productId: string, qty: number) => {
    if (qty <= 0) {
      setCart((prev) => prev.filter((c) => c.product.product_id !== productId));
      return;
    }
    setCart((prev) => prev.map((c) => (c.product.product_id === productId ? { ...c, quantity: qty } : c)));
  }, []);

  const clearCart = useCallback(() => setCart([]), []);

  const toggleWishlist = useCallback(
    (product: Product) => {
      setWishlist((prev) => {
        const exists = prev.some((p) => p.product_id === product.product_id);
        if (exists) {
          pushToast("Removed from Wishlist", product.title.slice(0, 35), "info");
          return prev.filter((p) => p.product_id !== product.product_id);
        }
        fireInteraction(product.product_id, "wishlist");
        pushToast("Saved to Wishlist", product.title.slice(0, 38), "success");
        return [product, ...prev];
      });
    },
    [fireInteraction, pushToast]
  );

  const trackView = useCallback(
    (product: Product, fromRec = false) => {
      setRecentViewed((prev) => [product, ...prev.filter((p) => p.product_id !== product.product_id)].slice(0, 8));
      fireInteraction(product.product_id, fromRec ? "click" : "view", fromRec);
    },
    [fireInteraction]
  );

  return (
    <AppContext.Provider
      value={{
        user,
        activeUserId,
        sessionId,
        selectedModel,
        setSelectedModel,
        setActiveUserIdOverride: setUserOverride,
        darkMode,
        toggleDarkMode: () => setDarkMode((d) => !d),
        cart,
        wishlist,
        recentViewed,
        cartOpen,
        setCartOpen,
        wishlistOpen,
        setWishlistOpen,
        setAuthUser,
        signOut,
        addToCart,
        removeFromCart,
        updateCartQty,
        clearCart,
        toggleWishlist,
        trackView,
        toasts,
        pushToast,
      }}
    >
      {children}
    </AppContext.Provider>
  );
};

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProvider");
  return ctx;
}
