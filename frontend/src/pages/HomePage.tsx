import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  ChevronLeft,
  ChevronRight,
  Filter,
  Flame,
  Layers,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Star,
  X,
  Zap,
} from "lucide-react";
import { api } from "../api/client";
import { ProductCard } from "../components/ProductCard";
import { SkeletonCard } from "../components/SkeletonCard";
import { useApp } from "../context/AppContext";
import type { ModelType, Product } from "../types";
import { formatINR } from "../utils/currency";

const MODEL_OPTIONS: Array<{ id: ModelType; label: string; desc: string }> = [
  { id: "hybrid", label: "Hybrid", desc: "ALS + KNN + Content + Pop" },
  { id: "als", label: "ALS (MF)", desc: "Implicit Matrix Factorization" },
  { id: "item_knn", label: "Item-KNN", desc: "Item Cosine Shrinkage" },
  { id: "user_knn", label: "User-KNN", desc: "User Neighborhoods" },
  { id: "content", label: "Content", desc: "TF-IDF + Metadata FAISS" },
  { id: "ncf", label: "Neural CF", desc: "PyTorch NeuMF" },
  { id: "popularity", label: "Popularity", desc: "Time-Decayed Baseline" },
];

const PRICE_PRESETS: Array<{ label: string; min: number; max: number }> = [
  { label: "Any Price", min: 0, max: 500000 },
  { label: "Under ₹500", min: 0, max: 500 },
  { label: "₹500 – ₹1,500", min: 500, max: 1500 },
  { label: "₹1,500 – ₹5,000", min: 1500, max: 5000 },
  { label: "₹5,000 – ₹15,000", min: 5000, max: 15000 },
  { label: "Over ₹15,000", min: 15000, max: 500000 },
];

const PLATFORM_FILTERS = ["All", "Amazon India", "Flipkart", "Myntra", "AJIO", "Meesho"];

interface Props {
  searchQuery: string;
}

const HomePage: React.FC<Props> = ({ searchQuery }) => {
  const [searchParams, setSearchParams] = useSearchParams();
  const { activeUserId, selectedModel, recentViewed } = useApp();
  const [selectedCategory, setSelectedCategory] = useState<string>("All");
  const [selectedBrands, setSelectedBrands] = useState<string[]>(() => {
    const b = searchParams.get("brand");
    return b ? [b] : [];
  });
  const [brandFilterText, setBrandFilterText] = useState("");

  useEffect(() => {
    const b = searchParams.get("brand");
    if (b) {
      setSelectedBrands([b]);
      setTimeout(() => {
        document.getElementById("catalog-results")?.scrollIntoView({ behavior: "smooth" });
      }, 60);
    }
  }, [searchParams]);
  const [minPrice, setMinPrice] = useState<number>(0);
  const [maxPrice, setMaxPrice] = useState<number>(500000);
  const [draftMin, setDraftMin] = useState<string>("");
  const [draftMax, setDraftMax] = useState<string>("");
  const [minRating, setMinRating] = useState<number>(0);
  const [inStockOnly, setInStockOnly] = useState<boolean>(false);
  const [bestPlatform, setBestPlatform] = useState<string>("All");
  const [sortBy, setSortBy] = useState<string>("relevance");
  const [page, setPage] = useState<number>(1);
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);

  // Fresh seed per page load/refresh + session exclusion list so refreshing always shows new products
  const [refreshSeed, setRefreshSeed] = useState<number>(() => Math.floor(Math.random() * 1_000_000) + 1);
  const [excludeIds, setExcludeIds] = useState<string[]>(() => {
    try {
      const raw = sessionStorage.getItem("buysmart_seen_pids");
      return raw ? (JSON.parse(raw) as string[]) : [];
    } catch {
      return [];
    }
  });

  // Reset to page 1 when filters or search change
  useEffect(() => {
    setPage(1);
  }, [searchQuery, selectedCategory, selectedBrands, minPrice, maxPrice, minRating, inStockOnly, bestPlatform, sortBy]);

  const { data: catData } = useQuery({
    queryKey: ["categories"],
    queryFn: api.categories,
    staleTime: 300_000,
  });

  const { data: recData, isLoading: recLoading } = useQuery({
    queryKey: ["recommend", activeUserId, selectedModel, selectedCategory, refreshSeed],
    queryFn: () => api.recommend(activeUserId, selectedModel, 12, selectedCategory, refreshSeed, excludeIds),
    staleTime: 0,
  });

  const { data: trendData, isLoading: trendLoading } = useQuery({
    queryKey: ["trending", selectedCategory, refreshSeed],
    queryFn: () => api.recommend("guest", "popularity", 8, selectedCategory, refreshSeed + 7, excludeIds),
    staleTime: 0,
  });

  // Record shown items so the next browser refresh surfaces fresh products
  useEffect(() => {
    const shown = [
      ...(recData?.items || []).slice(0, 8).map((i) => i.product_id),
      ...(trendData?.items || []).slice(0, 4).map((i) => i.product_id),
    ];
    if (shown.length > 0) {
      try {
        const merged = Array.from(new Set([...excludeIds, ...shown])).slice(-36);
        sessionStorage.setItem("buysmart_seen_pids", JSON.stringify(merged));
      } catch {
        // ignore storage quota
      }
    }
  }, [recData, trendData]);

  const latestViewed = recentViewed[0];
  const { data: becauseData } = useQuery({
    queryKey: ["because-viewed", latestViewed?.product_id],
    queryFn: () => api.similar(latestViewed!.product_id, 4),
    enabled: Boolean(latestViewed),
    staleTime: 60_000,
  });

  const { data: catalogData, isLoading: catalogLoading } = useQuery({
    queryKey: [
      "catalog",
      searchQuery,
      selectedCategory,
      selectedBrands.join(","),
      brandFilterText,
      minPrice,
      maxPrice,
      minRating,
      inStockOnly,
      bestPlatform,
      sortBy,
      refreshSeed,
      page,
    ],
    queryFn: () =>
      api.products({
        q: searchQuery,
        category: selectedCategory,
        brands: selectedBrands.join(","),
        brand_q: brandFilterText,
        min_price: minPrice,
        max_price: maxPrice,
        min_rating: minRating,
        in_stock_only: inStockOnly,
        best_platform: bestPlatform,
        sort: sortBy,
        refresh_seed: refreshSeed,
        page,
        page_size: 24,
      }),
    staleTime: 10_000,
  });

  const catalogItems: Product[] = catalogData?.items || [];
  const totalItems = catalogData?.total ?? 0;
  const totalPages = catalogData?.total_pages ?? 1;
  const facets = catalogData?.facets;

  const toggleBrand = (brand: string) => {
    if (searchParams.get("brand")) setSearchParams({});
    setSelectedBrands((prev) =>
      prev.includes(brand) ? prev.filter((b) => b !== brand) : [...prev, brand]
    );
  };

  const applyCustomPrice = (e: React.FormEvent) => {
    e.preventDefault();
    const lo = draftMin.trim() ? Math.max(0, Number(draftMin)) : 0;
    const hi = draftMax.trim() ? Math.max(lo, Number(draftMax)) : 500000;
    setMinPrice(lo);
    setMaxPrice(hi);
  };

  const resetAllFilters = () => {
    if (searchParams.get("brand")) setSearchParams({});
    setSelectedCategory("All");
    setSelectedBrands([]);
    setBrandFilterText("");
    setMinPrice(0);
    setMaxPrice(500000);
    setDraftMin("");
    setDraftMax("");
    setMinRating(0);
    setInStockOnly(false);
    setBestPlatform("All");
    setSortBy("relevance");
  };

  const hasActiveFilters =
    selectedCategory !== "All" ||
    selectedBrands.length > 0 ||
    minPrice > 0 ||
    maxPrice < 500000 ||
    minRating > 0 ||
    inStockOnly ||
    bestPlatform !== "All";

  const visibleBrands = facets?.brands || [];

  const FilterSidebarBody = (
    <div className="space-y-6 text-xs">
      <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-800 pb-3">
        <span className="font-display text-sm font-extrabold flex items-center gap-1.5">
          <Filter className="h-4 w-4 text-indigo-500" />
          Filters
        </span>
        {hasActiveFilters && (
          <button
            type="button"
            onClick={resetAllFilters}
            className="inline-flex items-center gap-1 text-[11px] font-bold text-indigo-600 dark:text-indigo-400 hover:underline"
          >
            <RotateCcw className="h-3 w-3" /> Clear all
          </button>
        )}
      </div>

      {/* Department / Category */}
      <div className="space-y-1.5">
        <div className="font-bold text-slate-900 dark:text-white uppercase tracking-wider text-[11px]">
          Department
        </div>
        <button
          type="button"
          onClick={() => setSelectedCategory("All")}
          className={`flex w-full items-center justify-between rounded-lg px-2 py-1.5 text-left transition ${
            selectedCategory === "All"
              ? "bg-indigo-50 dark:bg-indigo-950/60 font-bold text-indigo-700 dark:text-indigo-300"
              : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
          }`}
        >
          <span>All Departments</span>
        </button>
        {(facets?.categories || catData?.categories || []).map((c: any) => (
          <button
            key={c.category}
            type="button"
            onClick={() => setSelectedCategory(c.category)}
            className={`flex w-full items-center justify-between rounded-lg px-2 py-1.5 text-left transition ${
              selectedCategory === c.category
                ? "bg-indigo-50 dark:bg-indigo-950/60 font-bold text-indigo-700 dark:text-indigo-300"
                : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
            }`}
          >
            <span className="truncate">{c.category}</span>
            <span className="text-[11px] text-slate-400">{c.count}</span>
          </button>
        ))}
      </div>

      {/* Customer Rating (Amazon / Flipkart style) */}
      <div className="space-y-1.5 border-t border-slate-200 dark:border-slate-800 pt-4">
        <div className="font-bold text-slate-900 dark:text-white uppercase tracking-wider text-[11px]">
          Customer Review
        </div>
        {[4, 3, 2, 0].map((r) => (
          <button
            key={r}
            type="button"
            onClick={() => setMinRating(r)}
            className={`flex w-full items-center gap-1.5 rounded-lg px-2 py-1.5 text-left transition ${
              minRating === r
                ? "bg-indigo-50 dark:bg-indigo-950/60 font-bold text-indigo-700 dark:text-indigo-300"
                : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
            }`}
          >
            {r > 0 ? (
              <>
                <span className="flex items-center text-amber-400">
                  {Array.from({ length: 5 }).map((_, idx) => (
                    <Star
                      key={idx}
                      className={`h-3.5 w-3.5 ${idx < r ? "fill-current" : "text-slate-300 dark:text-slate-700"}`}
                    />
                  ))}
                </span>
                <span>&amp; Up</span>
              </>
            ) : (
              <span>All Ratings</span>
            )}
          </button>
        ))}
      </div>

      {/* Price (INR) */}
      <div className="space-y-2 border-t border-slate-200 dark:border-slate-800 pt-4">
        <div className="font-bold text-slate-900 dark:text-white uppercase tracking-wider text-[11px]">
          Price (INR ₹)
        </div>
        <div className="space-y-1">
          {PRICE_PRESETS.map((p) => {
            const active = minPrice === p.min && maxPrice === p.max;
            return (
              <button
                key={p.label}
                type="button"
                onClick={() => {
                  setMinPrice(p.min);
                  setMaxPrice(p.max);
                  setDraftMin(p.min > 0 ? String(p.min) : "");
                  setDraftMax(p.max < 500000 ? String(p.max) : "");
                }}
                className={`block w-full rounded-lg px-2 py-1 text-left transition ${
                  active
                    ? "bg-indigo-50 dark:bg-indigo-950/60 font-bold text-indigo-700 dark:text-indigo-300"
                    : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                }`}
              >
                {p.label}
              </button>
            );
          })}
        </div>
        <form onSubmit={applyCustomPrice} className="flex items-center gap-1.5 pt-1">
          <input
            type="number"
            min={0}
            value={draftMin}
            onChange={(e) => setDraftMin(e.target.value)}
            placeholder="₹ Min"
            className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2 py-1.5 text-xs"
          />
          <span className="text-slate-400">–</span>
          <input
            type="number"
            min={0}
            value={draftMax}
            onChange={(e) => setDraftMax(e.target.value)}
            placeholder="₹ Max"
            className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2 py-1.5 text-xs"
          />
          <button
            type="submit"
            className="rounded-lg bg-slate-900 dark:bg-indigo-600 px-2.5 py-1.5 font-bold text-white hover:opacity-90"
          >
            Go
          </button>
        </form>
      </div>

      {/* Brand Checkboxes */}
      <div className="space-y-2 border-t border-slate-200 dark:border-slate-800 pt-4">
        <div className="font-bold text-slate-900 dark:text-white uppercase tracking-wider text-[11px]">
          Brand
        </div>
        <input
          type="text"
          value={brandFilterText}
          onChange={(e) => setBrandFilterText(e.target.value)}
          placeholder="Find a brand..."
          className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-1.5 text-xs"
        />
        <div className="max-h-44 overflow-y-auto space-y-1 pr-1">
          {visibleBrands.map((b) => (
            <label
              key={b.brand}
              className="flex items-center justify-between gap-2 rounded-md px-1.5 py-1 hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
            >
              <span className="flex items-center gap-2 min-w-0">
                <input
                  type="checkbox"
                  checked={selectedBrands.includes(b.brand)}
                  onChange={() => toggleBrand(b.brand)}
                  className="rounded accent-indigo-600"
                />
                <span className="truncate">{b.brand}</span>
              </span>
              <span className="text-[10px] text-slate-400">{b.count}</span>
            </label>
          ))}
        </div>
      </div>

      {/* Best Price Storefront Filter */}
      <div className="space-y-1.5 border-t border-slate-200 dark:border-slate-800 pt-4">
        <div className="font-bold text-slate-900 dark:text-white uppercase tracking-wider text-[11px]">
          Lowest Price Store
        </div>
        <select
          value={bestPlatform}
          onChange={(e) => setBestPlatform(e.target.value)}
          className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-1.5 text-xs font-medium"
        >
          {PLATFORM_FILTERS.map((pf) => (
            <option key={pf} value={pf}>
              {pf === "All" ? "All Marketplaces" : pf}
            </option>
          ))}
        </select>
      </div>

      {/* Availability */}
      <div className="border-t border-slate-200 dark:border-slate-800 pt-4">
        <label className="flex items-center gap-2 font-semibold cursor-pointer">
          <input
            type="checkbox"
            checked={inStockOnly}
            onChange={(e) => setInStockOnly(e.target.checked)}
            className="rounded accent-indigo-600"
          />
          Exclude Out of Stock
        </label>
      </div>
    </div>
  );

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 space-y-10">
      {/* Hero Banner (hidden when actively searching so user sees ONLY searched products) */}
      {!searchQuery.trim() && (
        <motion.section
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-indigo-600 via-violet-600 to-pink-600 p-6 sm:p-10 text-white shadow-2xl"
        >
          <div className="relative z-10 max-w-2xl space-y-3">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white/20 backdrop-blur px-3 py-1 text-xs font-semibold">
              <Zap className="h-3.5 w-3.5 text-amber-300" />
              Compare Prices Across India&apos;s Top Stores
            </span>
            <h1 className="font-display text-3xl sm:text-4xl font-extrabold tracking-tight leading-tight">
              Buy Smart — Find the Right Product at the Best Price
            </h1>
            <p className="text-sm sm:text-base text-indigo-100">
              Shop Electronics, Home &amp; Kitchen, Fashion, Sports, Appliances &amp; Beauty in ₹ INR, compare price gaps across Amazon India, Flipkart, Myntra, AJIO &amp; Meesho, and check out on your preferred app.
            </p>
          </div>
          <div className="pointer-events-none absolute -right-12 -top-12 h-64 w-64 rounded-full bg-pink-400/30 blur-3xl" />
          <div className="pointer-events-none absolute -bottom-16 right-24 h-56 w-56 rounded-full bg-indigo-300/25 blur-3xl" />
        </motion.section>
      )}

      {/* Quick Department Chips */}
      {!searchQuery.trim() && (
        <section className="flex items-center gap-2 overflow-x-auto no-scrollbar pb-1">
          <button
            type="button"
            onClick={() => setSelectedCategory("All")}
            className={`shrink-0 rounded-full px-4 py-2 text-xs font-bold transition ${
              selectedCategory === "All"
                ? "bg-slate-900 dark:bg-white text-white dark:text-slate-900 shadow"
                : "bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 hover:border-indigo-400"
            }`}
          >
            All Departments
          </button>
          {(catData?.categories || []).map((c) => (
            <button
              key={c.category}
              type="button"
              onClick={() => setSelectedCategory(c.category)}
              className={`shrink-0 rounded-full px-4 py-2 text-xs font-bold transition ${
                selectedCategory === c.category
                  ? "bg-indigo-600 text-white shadow"
                  : "bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 hover:border-indigo-400"
              }`}
            >
              {c.category} <span className="opacity-65 ml-1">({c.count})</span>
            </button>
          ))}
        </section>
      )}

      {/* Picked For You (clean consumer view — rotates fresh items on refresh) */}
      {!searchQuery.trim() && (
        <section className="space-y-4">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="font-display text-xl sm:text-2xl font-extrabold flex items-center gap-2">
                <Sparkles className="h-5 w-5 text-indigo-500" />
                Picked For You
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Curated products matching your browsing and category interests
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                const currentIds = (recData?.items || []).slice(0, 8).map((i) => i.product_id);
                setExcludeIds((prev) => Array.from(new Set([...prev, ...currentIds])).slice(-36));
                setRefreshSeed(Math.floor(Math.random() * 1_000_000) + 1);
              }}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 px-3 py-1.5 text-xs font-bold hover:bg-slate-100 dark:hover:bg-slate-800 transition"
            >
              <RefreshCw className="h-3.5 w-3.5 text-indigo-500" />
              Show New Picks
            </button>
          </div>

          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
            {recLoading
              ? Array.from({ length: 8 }).map((_, i) => <SkeletonCard key={i} />)
              : (recData?.items || []).slice(0, 8).map((p) => (
                  <ProductCard key={`rec-${p.product_id}`} product={p} fromRecommendation />
                ))}
          </div>
        </section>
      )}

      {/* Contextual: Because You Viewed X */}
      {latestViewed && becauseData && becauseData.similar.length > 0 && !searchQuery.trim() && (
        <section className="space-y-4">
          <h2 className="font-display text-xl font-extrabold flex items-center gap-2">
            <Layers className="h-5 w-5 text-pink-500" />
            Because You Viewed{" "}
            <span className="text-indigo-600 dark:text-indigo-400 truncate max-w-md">{latestViewed.title}</span>
          </h2>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            {becauseData.similar.map((p) => (
              <ProductCard key={`because-${p.product_id}`} product={p} fromRecommendation />
            ))}
          </div>
        </section>
      )}

      {/* Trending Now */}
      {!searchQuery.trim() && (
        <section className="space-y-4">
          <h2 className="font-display text-xl font-extrabold flex items-center gap-2">
            <Flame className="h-5 w-5 text-amber-500" />
            Trending Now
          </h2>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            {trendLoading
              ? Array.from({ length: 4 }).map((_, i) => <SkeletonCard key={i} />)
              : (trendData?.items || []).slice(0, 4).map((p) => (
                  <ProductCard key={`trend-${p.product_id}`} product={p} fromRecommendation />
                ))}
          </div>
        </section>
      )}

      {/* Amazon/Flipkart-Style Catalog + Left Filter Sidebar */}
      <section id="catalog-results" className="scroll-mt-20">
        <div className="flex flex-col lg:flex-row gap-6 items-start">
          {/* Desktop Left Filter Sidebar */}
          <aside className="hidden lg:block w-64 shrink-0 sticky top-20 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-soft">
            {FilterSidebarBody}
          </aside>

          {/* Main Results Column */}
          <div className="flex-1 min-w-0 space-y-4 w-full">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
              <div className="flex items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => setMobileFiltersOpen(true)}
                  className="lg:hidden inline-flex items-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 px-3 py-1.5 text-xs font-bold"
                >
                  <Filter className="h-3.5 w-3.5 text-indigo-500" /> Filters
                </button>
                <div className="text-sm font-bold">
                  {searchQuery.trim() ? (
                    <span>
                      Results for <span className="text-indigo-600 dark:text-indigo-400">&ldquo;{searchQuery}&rdquo;</span>
                    </span>
                  ) : (
                    "All Products"
                  )}{" "}
                  <span className="text-slate-400 font-normal">({totalItems.toLocaleString("en-IN")} items)</span>
                </div>
              </div>

              <div className="flex items-center gap-2 text-xs">
                <span className="text-slate-500 hidden sm:inline">Sort by:</span>
                <select
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value)}
                  className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-1.5 font-semibold"
                >
                  <option value="relevance">Featured / Relevance</option>
                  <option value="popular">Popularity</option>
                  <option value="price_asc">Price: Low to High</option>
                  <option value="price_desc">Price: High to Low</option>
                  <option value="rating">Avg. Customer Review</option>
                </select>
              </div>
            </div>

            {/* Active Filter Chips */}
            {(hasActiveFilters || searchQuery.trim()) && (
              <div className="flex flex-wrap items-center gap-2">
                {selectedCategory !== "All" && (
                  <button
                    type="button"
                    onClick={() => setSelectedCategory("All")}
                    className="inline-flex items-center gap-1 rounded-full bg-indigo-100 dark:bg-indigo-950 px-3 py-1 text-xs font-semibold text-indigo-700 dark:text-indigo-300"
                  >
                    Dept: {selectedCategory} <X className="h-3 w-3" />
                  </button>
                )}
                {selectedBrands.map((b) => (
                  <button
                    key={b}
                    type="button"
                    onClick={() => toggleBrand(b)}
                    className="inline-flex items-center gap-1 rounded-full bg-indigo-100 dark:bg-indigo-950 px-3 py-1 text-xs font-semibold text-indigo-700 dark:text-indigo-300"
                  >
                    Brand: {b} <X className="h-3 w-3" />
                  </button>
                ))}
                {minRating > 0 && (
                  <button
                    type="button"
                    onClick={() => setMinRating(0)}
                    className="inline-flex items-center gap-1 rounded-full bg-amber-100 dark:bg-amber-950 px-3 py-1 text-xs font-semibold text-amber-800 dark:text-amber-300"
                  >
                    {minRating}★ &amp; Up <X className="h-3 w-3" />
                  </button>
                )}
                {(minPrice > 0 || maxPrice < 500000) && (
                  <button
                    type="button"
                    onClick={() => {
                      setMinPrice(0);
                      setMaxPrice(500000);
                      setDraftMin("");
                      setDraftMax("");
                    }}
                    className="inline-flex items-center gap-1 rounded-full bg-emerald-100 dark:bg-emerald-950 px-3 py-1 text-xs font-semibold text-emerald-700 dark:text-emerald-300"
                  >
                    {formatINR(minPrice)} – {maxPrice >= 500000 ? "Max" : formatINR(maxPrice)} <X className="h-3 w-3" />
                  </button>
                )}
                {bestPlatform !== "All" && (
                  <button
                    type="button"
                    onClick={() => setBestPlatform("All")}
                    className="inline-flex items-center gap-1 rounded-full bg-pink-100 dark:bg-pink-950 px-3 py-1 text-xs font-semibold text-pink-700 dark:text-pink-300"
                  >
                    Best on: {bestPlatform} <X className="h-3 w-3" />
                  </button>
                )}
              </div>
            )}

            {/* Product Grid */}
            {catalogLoading ? (
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
                {Array.from({ length: 9 }).map((_, i) => (
                  <SkeletonCard key={i} />
                ))}
              </div>
            ) : catalogItems.length === 0 ? (
              <div className="rounded-3xl border border-dashed border-slate-300 dark:border-slate-700 p-12 text-center space-y-3">
                <div className="text-sm font-semibold text-slate-600 dark:text-slate-300">
                  No products matched your search or selected filters.
                </div>
                <button
                  type="button"
                  onClick={resetAllFilters}
                  className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-bold text-white hover:bg-indigo-500"
                >
                  Reset All Filters
                </button>
              </div>
            ) : (
              <>
                <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
                  {catalogItems.map((p) => (
                    <ProductCard key={p.product_id} product={p} />
                  ))}
                </div>

                {/* Pagination */}
                {totalPages > 1 && (
                  <div className="flex items-center justify-center gap-2 pt-4">
                    <button
                      type="button"
                      disabled={page <= 1}
                      onClick={() => {
                        setPage((p) => Math.max(1, p - 1));
                        document.getElementById("catalog-results")?.scrollIntoView({ behavior: "smooth" });
                      }}
                      className="inline-flex items-center gap-1 rounded-xl border border-slate-200 dark:border-slate-700 px-3 py-2 text-xs font-semibold disabled:opacity-40 hover:bg-slate-100 dark:hover:bg-slate-800"
                    >
                      <ChevronLeft className="h-4 w-4" /> Prev
                    </button>
                    <span className="px-3 text-xs font-semibold text-slate-500">
                      Page {page} of {totalPages}
                    </span>
                    <button
                      type="button"
                      disabled={page >= totalPages}
                      onClick={() => {
                        setPage((p) => Math.min(totalPages, p + 1));
                        document.getElementById("catalog-results")?.scrollIntoView({ behavior: "smooth" });
                      }}
                      className="inline-flex items-center gap-1 rounded-xl border border-slate-200 dark:border-slate-700 px-3 py-2 text-xs font-semibold disabled:opacity-40 hover:bg-slate-100 dark:hover:bg-slate-800"
                    >
                      Next <ChevronRight className="h-4 w-4" />
                    </button>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      </section>

      {/* Mobile Filter Drawer */}
      {mobileFiltersOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-950/60" onClick={() => setMobileFiltersOpen(false)} />
          <div className="relative z-10 h-full w-80 max-w-full overflow-y-auto bg-white dark:bg-slate-900 p-5 shadow-2xl">
            <div className="flex justify-end mb-2">
              <button
                type="button"
                onClick={() => setMobileFiltersOpen(false)}
                className="rounded-lg p-1.5 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {FilterSidebarBody}
          </div>
        </div>
      )}
    </div>
  );
};

export default HomePage;
