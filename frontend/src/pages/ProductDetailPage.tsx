import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Check,
  ExternalLink,
  Heart,
  ShoppingBag,
  Sparkles,
  Star,
  TrendingDown,
  Users,
} from "lucide-react";
import { api } from "../api/client";
import { ProductCard } from "../components/ProductCard";
import { SkeletonCard } from "../components/SkeletonCard";
import { useApp } from "../context/AppContext";
import { formatINR } from "../utils/currency";
import { getCategoryPlaceholderDataUri } from "../utils/placeholder";

const ProductDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const { activeUserId, sessionId, addToCart, toggleWishlist, wishlist, pushToast } = useApp();
  const [userRating, setUserRating] = useState<number>(0);
  const [imgFailed, setImgFailed] = useState(false);
  const queryClient = useQueryClient();

  useEffect(() => {
    setUserRating(0);
    setImgFailed(false);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, [id]);

  const { data, isLoading, error } = useQuery({
    queryKey: ["product-similar", id],
    queryFn: () => api.similar(id!, 8),
    enabled: Boolean(id),
  });

  if (isLoading) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
        <div className="grid gap-8 md:grid-cols-2 animate-pulse">
          <div className="aspect-square rounded-3xl bg-slate-200 dark:bg-slate-800" />
          <div className="space-y-4">
            <div className="h-6 w-32 bg-slate-200 dark:bg-slate-800 rounded" />
            <div className="h-10 w-full bg-slate-200 dark:bg-slate-800 rounded" />
            <div className="h-28 w-full bg-slate-200 dark:bg-slate-800 rounded" />
          </div>
        </div>
      </div>
    );
  }

  if (error || !data?.product) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-16 text-center">
        <h2 className="text-xl font-bold mb-2">Product not found</h2>
        <Link to="/" className="text-indigo-600 font-semibold hover:underline">
          Back to Buy Smart
        </Link>
      </div>
    );
  }

  const product = data.product;
  const cmp = data.platform_comparison;
  const isWishlisted = wishlist.some((w) => w.product_id === product.product_id);
  const fallbackImg = getCategoryPlaceholderDataUri(product.category);
  const imgSrc = imgFailed || !product.image_url || product.image_url.startsWith("/api/")
    ? fallbackImg
    : product.image_url;

  const logOutboundRedirect = (platformName: string) => {
    api
      .logInteraction({
        user_id: activeUserId,
        product_id: product.product_id,
        event_type: "click",
        session_id: sessionId,
      })
      .then(() => {
        queryClient.invalidateQueries({ queryKey: ["activity-feed"] });
      })
      .catch(() => {});
    pushToast(`Redirecting to ${platformName}`, "Opening original product store in new tab", "info");
  };

  const submitRating = async (stars: number) => {
    setUserRating(stars);
    try {
      await api.logInteraction({
        user_id: activeUserId,
        product_id: product.product_id,
        event_type: "rating",
        value: stars,
        session_id: sessionId,
      });
      queryClient.invalidateQueries({ queryKey: ["recommend"] });
      pushToast(`Rated ${stars}/5 Stars`, "Thanks for your feedback!", "success");
    } catch {
      pushToast("Could not log rating", undefined, "error");
    }
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 space-y-12">
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 text-sm font-semibold text-slate-600 dark:text-slate-300 hover:text-indigo-600"
      >
        <ArrowLeft className="h-4 w-4" /> Back to Buy Smart Storefront
      </Link>

      <div className="grid gap-8 lg:grid-cols-12 items-start">
        <div className="lg:col-span-5 rounded-3xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-8 shadow-soft">
          <img
            src={imgSrc}
            alt={product.title}
            onError={() => setImgFailed(true)}
            className="mx-auto aspect-square w-full max-w-md object-contain"
          />
        </div>

        <div className="lg:col-span-7 space-y-5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-indigo-50 dark:bg-indigo-950 px-3 py-1 text-xs font-bold text-indigo-700 dark:text-indigo-300">
              {product.category}
            </span>
            <Link
              to={`/?brand=${encodeURIComponent(product.brand)}`}
              className="text-xs font-bold uppercase tracking-wider text-indigo-600 dark:text-indigo-400 hover:underline"
            >
              Visit the {product.brand} Store →
            </Link>
            {product.in_stock ? (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 dark:bg-emerald-950 px-2.5 py-0.5 text-xs font-semibold text-emerald-700 dark:text-emerald-300">
                <Check className="h-3 w-3" /> In Stock
              </span>
            ) : (
              <span className="rounded-full bg-rose-100 dark:bg-rose-950 px-2.5 py-0.5 text-xs font-semibold text-rose-700 dark:text-rose-300">
                Currently Out of Stock
              </span>
            )}
          </div>

          <h1 className="font-display text-2xl sm:text-3xl font-extrabold text-slate-900 dark:text-white leading-tight">
            {product.title}
          </h1>

          <div className="flex items-center gap-4">
            <div className="flex items-center gap-1 text-amber-500 font-bold">
              <Star className="h-5 w-5 fill-current" />
              <span>{product.average_rating.toFixed(1)}</span>
            </div>
            <span className="text-sm text-slate-500">{product.rating_number.toLocaleString("en-IN")} verified reviews</span>
          </div>

          <div className="flex flex-wrap items-baseline gap-3">
            <div className="text-3xl font-extrabold text-slate-900 dark:text-white">
              {formatINR(cmp?.best_price ?? product.price)}
            </div>
            {cmp && cmp.max_price_gap > 0 && (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 dark:bg-emerald-950/70 px-3 py-1 text-xs font-bold text-emerald-700 dark:text-emerald-300">
                <TrendingDown className="h-3.5 w-3.5" />
                Best on {cmp.best_platform} · Price gap up to {formatINR(cmp.max_price_gap)} ({cmp.max_price_gap_pct}% savings)
              </span>
            )}
          </div>

          <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-300">
            {product.description}
          </p>

          <div className="flex flex-wrap gap-3 pt-2">
            {cmp && (
              <a
                href={cmp.best_url}
                target="_blank"
                rel="noopener noreferrer"
                onClick={() => logOutboundRedirect(cmp.best_platform)}
                className="inline-flex items-center gap-2 rounded-2xl bg-gradient-to-r from-emerald-600 to-teal-600 px-5 py-3.5 text-sm font-bold text-white shadow-lg hover:opacity-95 transition"
              >
                <ExternalLink className="h-4 w-4" />
                Best Deal on {cmp.best_platform} ({formatINR(cmp.best_price)})
              </a>
            )}

            {cmp?.original_amazon_asin_url && (
              <a
                href={cmp.original_amazon_asin_url}
                target="_blank"
                rel="noopener noreferrer"
                onClick={() => logOutboundRedirect("Original Store Listing")}
                className="inline-flex items-center gap-2 rounded-2xl border border-amber-400 bg-amber-50 dark:bg-amber-950/40 px-4 py-3.5 text-sm font-bold text-amber-800 dark:text-amber-300 hover:bg-amber-100 dark:hover:bg-amber-900/50 transition"
              >
                <ExternalLink className="h-4 w-4" />
                Exact Original Listing
              </a>
            )}

            <button
              type="button"
              disabled={!product.in_stock}
              onClick={() => addToCart(product)}
              className="inline-flex items-center gap-2 rounded-2xl bg-indigo-600 px-5 py-3.5 text-sm font-bold text-white shadow-glow hover:bg-indigo-500 disabled:bg-slate-300 disabled:cursor-not-allowed transition"
            >
              <ShoppingBag className="h-4 w-4" />
              {product.in_stock ? "Add to Bag" : "Out of Stock"}
            </button>

            <button
              type="button"
              onClick={() => toggleWishlist(product)}
              className={`inline-flex items-center gap-2 rounded-2xl border px-4 py-3.5 text-sm font-bold transition ${
                isWishlisted
                  ? "border-pink-500 bg-pink-50 dark:bg-pink-950/50 text-pink-600"
                  : "border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
              }`}
            >
              <Heart className={`h-4 w-4 ${isWishlisted ? "fill-current" : ""}`} />
              {isWishlisted ? "Wishlisted" : "Wishlist"}
            </button>
          </div>

          {/* Interactive Rating Widget */}
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/60 p-4">
            <div className="text-xs font-bold uppercase tracking-wide text-slate-500 mb-2">
              Rate this product
            </div>
            <div className="flex items-center gap-1.5">
              {[1, 2, 3, 4, 5].map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => submitRating(s)}
                  aria-label={`Rate ${s} stars`}
                  className="rounded-lg p-1.5 hover:scale-110 transition"
                >
                  <Star
                    className={`h-6 w-6 ${
                      s <= userRating ? "text-amber-400 fill-current" : "text-slate-300 dark:text-slate-600"
                    }`}
                  />
                </button>
              ))}
              {userRating > 0 && (
                <span className="ml-2 text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                  Saved {userRating}/5!
                </span>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Multi-Platform Price Comparison & Redirect */}
      {cmp && (
        <section className="rounded-3xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-soft space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div>
              <h2 className="font-display text-xl font-extrabold flex items-center gap-2">
                <TrendingDown className="h-5 w-5 text-emerald-500" />
                Live Price Gap Across Available Stores
              </h2>
              <p className="text-xs text-slate-500">
                Only showing marketplaces where this {product.category} product is available.
              </p>
            </div>
            <div className="rounded-xl bg-indigo-50 dark:bg-indigo-950/60 px-3.5 py-2 text-xs font-bold text-indigo-700 dark:text-indigo-300">
              Spread: {formatINR(cmp.best_price)} – {formatINR(cmp.highest_price)} (Max Gap {formatINR(cmp.max_price_gap)})
            </div>
          </div>

          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {cmp.offers.map((offer) => (
              <div
                key={offer.platform_id}
                className={`flex flex-col sm:flex-row sm:items-center justify-between gap-3 py-3.5 px-3 rounded-xl ${
                  offer.is_best_price ? "bg-emerald-50/70 dark:bg-emerald-950/25" : ""
                }`}
              >
                <div className="flex items-center gap-3">
                  <span
                    className="h-3 w-3 rounded-full shrink-0"
                    style={{ backgroundColor: offer.color }}
                  />
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-sm">{offer.platform_name}</span>
                      <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[10px] font-semibold text-slate-600 dark:text-slate-300">
                        {offer.badge}
                      </span>
                      {offer.is_best_price && (
                        <span className="rounded-full bg-emerald-600 px-2 py-0.5 text-[10px] font-bold text-white">
                          LOWEST PRICE
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-500">{offer.delivery}</div>
                  </div>
                </div>

                <div className="flex items-center justify-between sm:justify-end gap-4">
                  <div className="text-right">
                    <div className="text-base font-extrabold text-slate-900 dark:text-white">
                      {formatINR(offer.price)}
                    </div>
                    {offer.is_best_price ? (
                      <div className="text-[11px] font-semibold text-emerald-600 dark:text-emerald-400">
                        Save {formatINR(offer.savings_vs_highest)} vs highest
                      </div>
                    ) : (
                      <div className="text-[11px] font-medium text-rose-500">
                        +{formatINR(offer.gap_from_best)} (+{offer.gap_from_best_pct}%) vs best
                      </div>
                    )}
                  </div>

                  <a
                    href={offer.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    onClick={() => logOutboundRedirect(offer.platform_name)}
                    className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-bold transition ${
                      offer.is_best_price
                        ? "bg-emerald-600 text-white hover:bg-emerald-500 shadow"
                        : "border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
                    }`}
                  >
                    <span>Buy on {offer.platform_name.split(" ")[0]}</span>
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Similar Products */}
      <section className="space-y-4">
        <div className="flex items-center gap-2">
          <Sparkles className="h-5 w-5 text-indigo-500" />
          <h2 className="font-display text-xl font-bold">Similar Products</h2>
        </div>
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
          {data.similar.length > 0
            ? data.similar.map((p) => <ProductCard key={p.product_id} product={p} fromRecommendation />)
            : Array.from({ length: 4 }).map((_, i) => <SkeletonCard key={i} />)}
        </div>
      </section>

      {/* Customers Also Bought */}
      <section className="space-y-4">
        <div className="flex items-center gap-2">
          <Users className="h-5 w-5 text-pink-500" />
          <h2 className="font-display text-xl font-bold">Customers Also Bought</h2>
        </div>
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
          {data.also_bought.map((p) => (
            <ProductCard key={p.product_id} product={p} fromRecommendation />
          ))}
        </div>
      </section>
    </div>
  );
};

export default ProductDetailPage;
