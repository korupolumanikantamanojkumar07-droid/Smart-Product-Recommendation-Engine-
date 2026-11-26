import type { AuthUser, PlatformComparison, Product, ProductFacets, RecommendationResponse } from "../types";

export const API_BASE = import.meta.env.VITE_API_URL || "/api";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options?.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Request failed");
  }
  return res.json() as Promise<T>;
}

export const api = {
  recommend: (
    userId: string,
    model = "hybrid",
    k = 10,
    category?: string,
    refreshSeed = 0,
    excludeIds: string[] = []
  ) => {
    const params = new URLSearchParams({
      user_id: userId,
      model,
      k: String(k),
      refresh_seed: String(refreshSeed),
    });
    if (category && category !== "All") params.set("category", category);
    if (excludeIds.length > 0) params.set("exclude_ids", excludeIds.join(","));
    return request<RecommendationResponse>(`/recommend?${params.toString()}`);
  },
  similar: (productId: string, k = 8) =>
    request<{
      product: Product;
      platform_comparison: PlatformComparison;
      similar: Product[];
      also_bought: Product[];
    }>(`/similar/${encodeURIComponent(productId)}?k=${k}`),
  products: (params: {
    q?: string;
    category?: string;
    brands?: string;
    brand_q?: string;
    min_price?: number;
    max_price?: number;
    min_rating?: number;
    in_stock_only?: boolean;
    best_platform?: string;
    sort?: string;
    refresh_seed?: number;
    page?: number;
    page_size?: number;
  }) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== null) qs.set(k, String(v));
    });
    return request<{
      items: Product[];
      total: number;
      page: number;
      page_size: number;
      total_pages: number;
      facets: ProductFacets;
    }>(`/products?${qs.toString()}`);
  },
  autocomplete: (q: string) =>
    request<{
      brand_matches: Array<{ brand: string; count: number }>;
      suggestions: Array<Pick<Product, "product_id" | "title" | "brand" | "category" | "price" | "image_url">>;
    }>(`/autocomplete?q=${encodeURIComponent(q)}&limit=8`),
  categories: () =>
    request<{ categories: Array<{ category: string; category_icon: string; count: number }> }>("/categories"),
  sampleUsers: () =>
    request<{
      users: Array<{ user_id: string; history_count: number }>;
      demo_user: { user_id: string; email: string; password: string };
    }>("/users/sample"),
  signup: (payload: { name: string; email: string; password: string }) =>
    request<AuthUser & { message: string }>("/signup", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  signin: (payload: { email: string; password: string }) =>
    request<AuthUser & { message: string }>("/signin", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  googleAuth: (payload: { name: string; email: string; google_sub?: string; avatar_url?: string }) =>
    request<AuthUser & { message: string; is_new_user: boolean }>("/auth/google", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  signout: (userId: string) =>
    request<{ status: string }>("/signout", {
      method: "POST",
      body: JSON.stringify({ user_id: userId }),
    }),
  logInteraction: (payload: {
    user_id: string;
    product_id: string;
    event_type:
      | "view"
      | "search"
      | "click"
      | "add-to-cart"
      | "remove-from-cart"
      | "wishlist"
      | "purchase"
      | "rating";
    value?: number;
    session_id?: string;
    from_recommendation?: boolean;
    model_used?: string;
  }) =>
    request<{ status: string; event_id: string; implicit_value: number }>("/interaction", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  checkout: (payload: {
    user_id: string;
    items: Array<{ product_id: string; quantity: number; price: number }>;
    session_id?: string;
  }) =>
    request<{ status: string; order_id: string; total: number; items_count: number }>("/checkout", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  compareCart: (items: Array<{ product_id: string; quantity: number; price: number }>) =>
    request<{
      platforms: Array<{
        platform_id: string;
        platform_name: string;
        color: string;
        delivery: string;
        total: number;
        checkout_url: string;
        is_best: boolean;
        savings_vs_highest: number;
        gap_from_best: number;
        item_links: Array<{ product_id: string; title: string; price: number; quantity: number; url: string }>;
      }>;
    }>("/cart/compare", {
      method: "POST",
      body: JSON.stringify({ items }),
    }),
  metrics: () => request<Record<string, any>>("/metrics"),
  activityFeed: (limit = 30) => request<{ feed: any[]; summary: Record<string, any> }>(`/activity/feed?limit=${limit}`),
  retrainFromExcel: () => request<Record<string, any>>("/retrain/excel", { method: "POST" }),
  exportExcelUrl: `${API_BASE}/export/excel`,
};
