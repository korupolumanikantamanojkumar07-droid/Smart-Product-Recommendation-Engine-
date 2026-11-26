import type { AuthUser, PlatformComparison, PlatformOffer, Product, ProductFacets, RecommendationResponse } from "../types";

interface StaticCatalogItem extends Product {
  source_platform?: string;
  direct_url?: string;
}

const PLATFORMS: Record<string, { id: string; name: string; badge: string; color: string; delivery: string }> = {
  amazon: { id: "amazon", name: "Amazon India", badge: "Verified Store", color: "#FF9900", delivery: "1-2 days · Prime Eligible" },
  flipkart: { id: "flipkart", name: "Flipkart", badge: "Assured", color: "#2874F0", delivery: "2-3 days · Open Box Delivery" },
  myntra: { id: "myntra", name: "Myntra", badge: "Style Pick", color: "#FF3F6C", delivery: "2-4 days · Easy Returns" },
  ajio: { id: "ajio", name: "AJIO", badge: "Curated", color: "#2C4152", delivery: "3-5 days · Free Delivery" },
  meesho: { id: "meesho", name: "Meesho", badge: "Value Deal", color: "#9F2089", delivery: "4-6 days · Value Shipping" },
};

const CATEGORY_PLATFORMS: Record<string, string[]> = {
  Electronics: ["amazon", "flipkart"],
  "Mobiles & Accessories": ["amazon", "flipkart"],
  "Office & Computers": ["amazon", "flipkart"],
  "Video Games": ["amazon", "flipkart"],
  Appliances: ["amazon", "flipkart"],
  "Audio & Instruments": ["amazon", "flipkart"],
  Automotive: ["amazon", "flipkart"],
  "Toys & Games": ["amazon", "flipkart", "meesho"],
  "Sports & Outdoors": ["amazon", "flipkart", "meesho"],
  "Home & Kitchen": ["amazon", "flipkart", "meesho"],
  "Health & Household": ["amazon", "flipkart", "meesho"],
  Fashion: ["amazon", "flipkart", "myntra", "ajio", "meesho"],
  "Beauty & Care": ["amazon", "flipkart", "myntra", "ajio", "meesho"],
};

let cachedCatalog: StaticCatalogItem[] | null = null;
let cachedMetrics: Record<string, any> | null = null;

async function loadCatalog(): Promise<StaticCatalogItem[]> {
  if (cachedCatalog) return cachedCatalog;
  const base = import.meta.env.BASE_URL || "/";
  const res = await fetch(`${base}static-data/catalog.json`);
  cachedCatalog = (await res.json()) as StaticCatalogItem[];
  return cachedCatalog;
}

async function loadMetrics(): Promise<Record<string, any>> {
  if (cachedMetrics) return cachedMetrics;
  const base = import.meta.env.BASE_URL || "/";
  const res = await fetch(`${base}static-data/metrics.json`);
  cachedMetrics = (await res.json()) as Record<string, any>;
  return cachedMetrics;
}

function hashFloat(seed: string): number {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0) / 0xffffffff;
}

function normalizeTok(tok: string): string {
  if (tok.length > 4 && tok.endsWith("es")) return tok.slice(0, -2);
  if (tok.length > 3 && tok.endsWith("s")) return tok.slice(0, -1);
  return tok;
}

function stripApos(s: string): string {
  return (s || "").toLowerCase().replace(/['’`]/g, "");
}

function buildPlatformUrl(pid: string, productId: string, title: string, brand: string): string {
  const clean = title.replace(/[^a-zA-Z0-9\s\-.]/g, " ").trim().split(/\s+/);
  const words = brand && brand.toLowerCase() !== "auraselect" && !title.toLowerCase().includes(brand.toLowerCase())
    ? [brand, ...clean.slice(0, 8)]
    : clean.slice(0, 9);
  const query = words.join(" ").trim() || productId;
  const q = encodeURIComponent(query);
  if (pid === "amazon") return `https://www.amazon.in/s?k=${q}`;
  if (pid === "flipkart") return `https://www.flipkart.com/search?q=${q}`;
  if (pid === "myntra") return `https://www.myntra.com/${query.replace(/[^a-zA-Z0-9\s]/g, " ").toLowerCase().trim().split(/\s+/).slice(0, 6).join("-")}`;
  if (pid === "ajio") return `https://www.ajio.com/search/?text=${q}`;
  return `https://www.meesho.com/search?q=${q}`;
}

export function buildStaticComparison(item: StaticCatalogItem): PlatformComparison {
  const ids = CATEGORY_PLATFORMS[item.category] || ["amazon", "flipkart"];
  const base = Math.max(49, Number(item.price || 499));
  const offers: PlatformOffer[] = ids.map((pid) => {
    const p = PLATFORMS[pid];
    let price = Math.round(base);
    let url = buildPlatformUrl(pid, item.product_id, item.title, item.brand);
    if (pid === item.source_platform && item.direct_url && (pid === "flipkart" || pid === "myntra")) {
      url = item.direct_url;
    } else if (pid === "flipkart") {
      price = Math.max(49, Math.round((base * (0.92 + 0.16 * hashFloat(`${item.product_id}:flipkart`))) / 10) * 10 - 1);
    } else if (pid === "myntra") {
      price = Math.max(49, Math.round((base * (0.94 + 0.18 * hashFloat(`${item.product_id}:myntra`))) / 10) * 10 - 1);
    } else if (pid === "ajio") {
      price = Math.max(49, Math.round((base * (0.93 + 0.21 * hashFloat(`${item.product_id}:ajio`))) / 10) * 10 - 1);
    } else if (pid === "meesho") {
      price = Math.max(49, Math.round((base * (0.86 + 0.18 * hashFloat(`${item.product_id}:meesho`))) / 10) * 10 - 1);
    }
    return {
      platform_id: pid,
      platform_name: p.name,
      badge: pid === item.source_platform && item.direct_url ? "Original Listing" : p.badge,
      color: p.color,
      delivery: p.delivery,
      price,
      url,
      is_best_price: false,
      gap_from_best: 0,
      gap_from_best_pct: 0,
      savings_vs_highest: 0,
    };
  });

  const lo = Math.min(...offers.map((o) => o.price));
  const hi = Math.max(...offers.map((o) => o.price));
  const maxGap = Math.round(hi - lo);
  offers.forEach((o) => {
    o.is_best_price = o.price === lo;
    o.gap_from_best = Math.round(o.price - lo);
    o.gap_from_best_pct = lo > 0 ? Number(((o.gap_from_best / lo) * 100).toFixed(1)) : 0;
    o.savings_vs_highest = Math.round(hi - o.price);
  });
  offers.sort((a, b) => a.price - b.price);
  const best = offers[0];
  return {
    currency: "INR",
    symbol: "₹",
    best_platform: best.platform_name,
    best_price: best.price,
    best_url: best.url,
    original_amazon_asin_url:
      item.direct_url && (item.source_platform === "flipkart" || item.source_platform === "myntra")
        ? item.direct_url
        : `https://www.amazon.com/dp/${item.product_id}`,
    highest_price: hi,
    max_price_gap: maxGap,
    max_price_gap_pct: hi > 0 ? Number(((maxGap / hi) * 100).toFixed(1)) : 0,
    offers,
  };
}

function getLocalHistory(): Record<string, { categories: Record<string, number>; brands: Record<string, number> }> {
  try {
    return JSON.parse(localStorage.getItem("buysmart_static_hist") || "{}");
  } catch {
    return {};
  }
}

function getLocalActivity(): any[] {
  try {
    return JSON.parse(localStorage.getItem("buysmart_static_feed") || "[]");
  } catch {
    return [];
  }
}

export const staticApi = {
  async recommend(
    userId: string,
    model = "hybrid",
    k = 10,
    category?: string,
    refreshSeed = 0,
    excludeIds: string[] = []
  ): Promise<RecommendationResponse> {
    const t0 = performance.now();
    const cat = await loadCatalog();
    const hist = getLocalHistory()[userId] || { categories: {}, brands: {} };
    const excl = new Set(excludeIds);
    let pool = cat.filter((p) => p.in_stock && (!category || category === "All" || p.category === category));
    const filtered = pool.filter((p) => !excl.has(p.product_id));
    if (filtered.length >= k) pool = filtered;

    const scored = pool.map((p) => {
      const catAffinity = hist.categories[p.category] || 0;
      const brandAffinity = hist.brands[p.brand] || 0;
      const pop = Math.log1p(p.rating_number) * 0.4 + p.average_rating;
      const jitter = refreshSeed > 0 ? hashFloat(`${refreshSeed}:${p.product_id}`) * 1.6 : 0;
      const reason =
        brandAffinity > 0
          ? `More from ${p.brand}`
          : catAffinity > 0
          ? `Because you explored ${p.category}`
          : `Trending in ${p.category}`;
      return { item: { ...p, reason }, score: catAffinity * 3 + brandAffinity * 4 + pop + jitter };
    });
    scored.sort((a, b) => b.score - a.score);
    return {
      user_id: userId,
      model,
      latency_ms: Number((performance.now() - t0).toFixed(2)),
      is_cold_start: Object.keys(hist.categories).length === 0,
      items: scored.slice(0, k).map((s) => s.item),
    };
  },

  async similar(productId: string, k = 8) {
    const cat = await loadCatalog();
    const product = cat.find((p) => p.product_id === productId) || cat[0];
    const cmp = buildStaticComparison(product);
    const sameCat = cat.filter((p) => p.product_id !== product.product_id && p.category === product.category && p.in_stock);
    const sameBrand = cat.filter((p) => p.product_id !== product.product_id && p.brand === product.brand && p.in_stock);
    const similar = [...sameBrand, ...sameCat].slice(0, k);
    const alsoBought = sameCat.slice(k, k * 2).length > 0 ? sameCat.slice(k, k * 2) : cat.slice(0, k);
    return { product, platform_comparison: cmp, similar, also_bought: alsoBought };
  },

  async products(params: Record<string, any>) {
    const cat = await loadCatalog();
    const q = String(params.q || "").trim();
    const tokens = stripApos(q).match(/[a-z0-9]+/g)?.map(normalizeTok) || [];
    const minP = Number(params.min_price ?? 0);
    const maxP = Number(params.max_price ?? 1000000);
    const minR = Number(params.min_rating ?? 0);

    const base = cat.filter((p) => {
      if (p.price < minP || p.price > maxP || p.average_rating < minR) return false;
      if (params.in_stock_only && !p.in_stock) return false;
      if (tokens.length > 0) {
        const hay = stripApos(`${p.title} ${p.brand} ${p.category}`);
        return tokens.every((t) => hay.includes(t));
      }
      return true;
    });

    const catMap: Record<string, number> = {};
    base.forEach((p) => {
      catMap[p.category] = (catMap[p.category] || 0) + 1;
    });
    const categories = Object.entries(catMap)
      .map(([category, count]) => ({ category, count }))
      .sort((a, b) => b.count - a.count);

    const byCat = params.category && params.category !== "All"
      ? base.filter((p) => p.category.toLowerCase() === String(params.category).toLowerCase())
      : base;

    const brandMap: Record<string, number> = {};
    byCat.forEach((p) => {
      brandMap[p.brand] = (brandMap[p.brand] || 0) + 1;
    });
    const bq = stripApos(String(params.brand_q || "").trim());
    const brands = Object.entries(brandMap)
      .filter(([b]) => !bq || stripApos(b).includes(bq))
      .map(([brand, count]) => ({ brand, count }))
      .sort((a, b) => b.count - a.count)
      .slice(0, 30);

    const selBrands = String(params.brands || "")
      .split(",")
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);
    let filtered = selBrands.length > 0
      ? byCat.filter((p) => selBrands.includes(p.brand.toLowerCase()))
      : byCat;

    if (params.best_platform && params.best_platform !== "All") {
      filtered = filtered.filter((p) => (p.best_platform || "").toLowerCase() === String(params.best_platform).toLowerCase());
    }

    const sort = String(params.sort || "relevance");
    if (sort === "price_asc") filtered = [...filtered].sort((a, b) => a.price - b.price);
    else if (sort === "price_desc") filtered = [...filtered].sort((a, b) => b.price - a.price);
    else if (sort === "rating") filtered = [...filtered].sort((a, b) => b.average_rating - a.average_rating || b.rating_number - a.rating_number);
    else if (sort === "relevance" && q) {
      const needle = stripApos(q);
      filtered = [...filtered].sort((a, b) => {
        const sa = (stripApos(a.brand) === needle ? 10 : stripApos(a.brand).includes(needle) ? 5 : 0) + (stripApos(a.title).includes(needle) ? 2 : 0);
        const sb = (stripApos(b.brand) === needle ? 10 : stripApos(b.brand).includes(needle) ? 5 : 0) + (stripApos(b.title).includes(needle) ? 2 : 0);
        return sb - sa || b.rating_number - a.rating_number;
      });
    } else if (sort === "relevance" && Number(params.refresh_seed || 0) > 0) {
      const seed = Number(params.refresh_seed);
      filtered = [...filtered].sort((a, b) => hashFloat(`${seed}:${a.product_id}`) - hashFloat(`${seed}:${b.product_id}`));
    }

    const page = Number(params.page || 1);
    const pageSize = Number(params.page_size || 24);
    const total = filtered.length;
    const totalPages = Math.max(1, Math.ceil(total / pageSize));
    const items = filtered.slice((page - 1) * pageSize, page * pageSize);

    return {
      items,
      total,
      page,
      page_size: pageSize,
      total_pages: total > 0 ? totalPages : 0,
      facets: {
        categories,
        brands,
        price_bounds: {
          min: byCat.length ? Math.min(...byCat.map((p) => p.price)) : 0,
          max: byCat.length ? Math.max(...byCat.map((p) => p.price)) : 50000,
        },
      } as ProductFacets,
    };
  },

  async autocomplete(q: string) {
    const cat = await loadCatalog();
    const needle = stripApos(q.trim());
    const brandCounts: Record<string, number> = {};
    cat.forEach((p) => {
      if (stripApos(p.brand).includes(needle)) brandCounts[p.brand] = (brandCounts[p.brand] || 0) + 1;
    });
    const brand_matches = Object.entries(brandCounts)
      .sort((a, b) => (stripApos(a[0]) === needle ? -1 : 1) - (stripApos(b[0]) === needle ? -1 : 1) || b[1] - a[1])
      .slice(0, 4)
      .map(([brand, count]) => ({ brand, count }));

    const res = await staticApi.products({ q, page_size: 8, sort: "relevance" });
    return { brand_matches, suggestions: res.items };
  },

  async categories() {
    const cat = await loadCatalog();
    const map: Record<string, { category: string; category_icon: string; count: number }> = {};
    cat.forEach((p) => {
      if (!map[p.category]) map[p.category] = { category: p.category, category_icon: p.category_icon, count: 0 };
      map[p.category].count += 1;
    });
    return { categories: Object.values(map).sort((a, b) => b.count - a.count) };
  },

  async signup(payload: { name: string; email: string; password: string }): Promise<AuthUser & { message: string }> {
    const users = JSON.parse(localStorage.getItem("buysmart_local_users") || "[]");
    const email = payload.email.trim().toLowerCase();
    if (users.some((u: any) => u.email === email)) throw new Error("An account with this email already exists");
    const user = { user_id: `USR_${Math.random().toString(36).slice(2, 8).toUpperCase()}`, name: payload.name, email, password: payload.password, token: "local-token", auth_provider: "local" };
    users.push(user);
    localStorage.setItem("buysmart_local_users", JSON.stringify(users));
    return { ...user, message: "Account created locally" };
  },

  async signin(payload: { email: string; password: string }): Promise<AuthUser & { message: string }> {
    const email = payload.email.trim().toLowerCase();
    if (email === "maya@buysmart.in" && payload.password === "Password123!") {
      return { user_id: "USR_DEMO01", name: "Maya Sharma", email, token: "demo-token", auth_provider: "local", message: "Signed in" };
    }
    const users = JSON.parse(localStorage.getItem("buysmart_local_users") || "[]");
    const found = users.find((u: any) => u.email === email && u.password === payload.password);
    if (!found) throw new Error("Invalid email or password");
    return { ...found, message: "Signed in" };
  },

  async googleAuth(payload: { name: string; email: string }): Promise<AuthUser & { message: string; is_new_user: boolean }> {
    const users = JSON.parse(localStorage.getItem("buysmart_local_users") || "[]");
    const email = payload.email.trim().toLowerCase();
    let found = users.find((u: any) => u.email === email);
    let is_new_user = false;
    if (!found) {
      is_new_user = true;
      found = { user_id: `USR_${Math.random().toString(36).slice(2, 8).toUpperCase()}`, name: payload.name, email, token: "google-token", auth_provider: "google" };
      users.push(found);
      localStorage.setItem("buysmart_local_users", JSON.stringify(users));
    }
    return { ...found, is_new_user, message: "Signed in with Google" };
  },

  async logInteraction(payload: { user_id: string; product_id: string; event_type: string; value?: number }) {
    const cat = await loadCatalog();
    const prod = cat.find((p) => p.product_id === payload.product_id);
    if (prod) {
      const allHist = getLocalHistory();
      const uh = allHist[payload.user_id] || { categories: {}, brands: {} };
      const w = payload.value || 1.5;
      uh.categories[prod.category] = (uh.categories[prod.category] || 0) + w;
      uh.brands[prod.brand] = (uh.brands[prod.brand] || 0) + w;
      allHist[payload.user_id] = uh;
      localStorage.setItem("buysmart_static_hist", JSON.stringify(allHist));
    }
    const feed = getLocalActivity();
    feed.unshift({ category: "Interaction", user_id: payload.user_id, action: payload.event_type, detail: payload.product_id, value: payload.value || 1, timestamp: new Date().toISOString() });
    localStorage.setItem("buysmart_static_feed", JSON.stringify(feed.slice(0, 30)));
    return { status: "logged", event_id: "LOCAL", implicit_value: payload.value || 1 };
  },

  async compareCart(items: Array<{ product_id: string; quantity: number; price: number }>) {
    const cat = await loadCatalog();
    const totals: Record<string, any> = {};
    for (const it of items) {
      const prod = cat.find((p) => p.product_id === it.product_id) || {
        product_id: it.product_id, title: it.product_id, brand: "", category: "Electronics", price: it.price,
      } as StaticCatalogItem;
      const cmp = buildStaticComparison(prod);
      for (const offer of cmp.offers) {
        if (!totals[offer.platform_id]) {
          totals[offer.platform_id] = { platform_id: offer.platform_id, platform_name: offer.platform_name, color: offer.color, delivery: offer.delivery, total: 0, checkout_url: offer.url, matched_items: 0, item_links: [] };
        }
        totals[offer.platform_id].total += offer.price * it.quantity;
        totals[offer.platform_id].matched_items += 1;
        totals[offer.platform_id].item_links.push({ product_id: it.product_id, title: prod.title, price: offer.price, quantity: it.quantity, url: offer.url });
      }
    }
    const list = Object.values(totals).filter((p: any) => p.matched_items === items.length);
    const platforms = (list.length ? list : Object.values(totals)).sort((a: any, b: any) => a.total - b.total);
    if (platforms.length) {
      const lo = platforms[0].total;
      const hi = platforms[platforms.length - 1].total;
      platforms.forEach((p: any) => {
        p.is_best = p.total === lo;
        p.savings_vs_highest = Math.round(hi - p.total);
        p.gap_from_best = Math.round(p.total - lo);
      });
    }
    return { platforms };
  },

  async metrics() {
    const m = await loadMetrics();
    const feed = getLocalActivity();
    return {
      ...m,
      live_excel: { users: 1, sign_ins: 1, interactions: feed.length, funnel: { views: feed.length, add_to_cart: 0, purchases: 0 }, orders: 0, revenue: 0, recommendations_logged: 0, excel_size_kb: 0 },
      recent_activity: feed,
    };
  },
};
