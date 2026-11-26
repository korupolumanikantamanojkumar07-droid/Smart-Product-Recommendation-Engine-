export type ModelType =
  | "hybrid"
  | "als"
  | "item_knn"
  | "user_knn"
  | "content"
  | "ncf"
  | "popularity";

export interface PlatformOffer {
  platform_id: string;
  platform_name: string;
  badge: string;
  color: string;
  delivery: string;
  price: number;
  url: string;
  is_best_price: boolean;
  gap_from_best: number;
  gap_from_best_pct: number;
  savings_vs_highest: number;
}

export interface PlatformComparison {
  currency: string;
  symbol: string;
  best_platform: string;
  best_price: number;
  best_url: string;
  original_amazon_asin_url?: string;
  highest_price: number;
  max_price_gap: number;
  max_price_gap_pct: number;
  offers: PlatformOffer[];
}

export interface ProductFacets {
  categories: Array<{ category: string; count: number }>;
  brands: Array<{ brand: string; count: number }>;
  price_bounds: { min: number; max: number };
}

export interface Product {
  product_id: string;
  title: string;
  brand: string;
  category: string;
  category_icon: string;
  price: number;
  price_imputed?: boolean;
  description: string;
  image_url: string;
  average_rating: number;
  rating_number: number;
  in_stock: boolean;
  best_platform?: string;
  best_price?: number;
  max_price_gap?: number;
  original_url?: string;
  rank?: number;
  score?: number;
  match_pct?: number;
  reason?: string;
  reason_type?: "behavior" | "trending" | "content" | "collaborative" | "hybrid" | "similar";
  model_used?: string;
}

export interface RecommendationResponse {
  user_id: string;
  model: string;
  latency_ms: number;
  is_cold_start: boolean;
  items: Product[];
}

export interface AuthUser {
  user_id: string;
  name: string;
  email: string;
  token: string;
  auth_provider?: string;
  avatar_url?: string;
}

export interface CartItem {
  product: Product;
  quantity: number;
}

export interface ActivityFeedItem {
  category: "Auth" | "Interaction" | "Order";
  user_id: string;
  action: string;
  detail: string;
  value: number;
  timestamp: string;
}
