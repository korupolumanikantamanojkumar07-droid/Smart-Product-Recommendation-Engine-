import React, { useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { Heart, ShoppingBag, Sparkles, Star } from "lucide-react";
import { useApp } from "../context/AppContext";
import type { Product } from "../types";
import { formatINR } from "../utils/currency";
import { getCategoryPlaceholderDataUri } from "../utils/placeholder";

interface Props {
  product: Product;
  fromRecommendation?: boolean;
}

export const ProductCard: React.FC<Props> = ({ product, fromRecommendation = false }) => {
  const { addToCart, toggleWishlist, wishlist, trackView } = useApp();
  const [imgFailed, setImgFailed] = useState(false);

  const isWishlisted = wishlist.some((w) => w.product_id === product.product_id);
  const fallbackImg = getCategoryPlaceholderDataUri(product.category);
  const imgSrc = imgFailed || !product.image_url || product.image_url.startsWith("/api/")
    ? fallbackImg
    : product.image_url;

  return (
    <motion.article
      layout
      whileHover={{ y: -4 }}
      transition={{ duration: 0.2 }}
      className="group relative flex flex-col rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900/90 p-3.5 shadow-soft hover:shadow-xl hover:border-indigo-300 dark:hover:border-indigo-700/80 transition-colors"
    >
      {/* Consumer-friendly badge */}
      {product.reason && (
        <div className="mb-2 flex items-center justify-between gap-1.5">
          <span className="inline-flex items-center gap-1 rounded-full bg-indigo-50 dark:bg-indigo-950/70 px-2.5 py-0.5 text-[11px] font-medium text-indigo-700 dark:text-indigo-300 truncate max-w-full">
            <Sparkles className="h-3 w-3 shrink-0" />
            <span className="truncate">{product.reason}</span>
          </span>
        </div>
      )}

      {/* Image */}
      <div className="relative aspect-square overflow-hidden rounded-xl bg-slate-100 dark:bg-slate-800/80 mb-3">
        <Link
          to={`/product/${product.product_id}`}
          onClick={() => trackView(product, fromRecommendation)}
          className="block h-full w-full focus:outline-none focus:ring-2 focus:ring-indigo-500 rounded-xl"
        >
          <img
            src={imgSrc}
            alt={product.title}
            loading="lazy"
            onError={() => setImgFailed(true)}
            className="h-full w-full object-contain p-2 transition-transform duration-300 group-hover:scale-105"
          />
        </Link>

        <button
          type="button"
          aria-label={isWishlisted ? "Remove from wishlist" : "Add to wishlist"}
          onClick={() => toggleWishlist(product)}
          className={`absolute top-2.5 right-2.5 rounded-full p-2 backdrop-blur-md transition-all focus:outline-none focus:ring-2 focus:ring-pink-500 ${
            isWishlisted
              ? "bg-pink-500 text-white shadow-md"
              : "bg-white/85 dark:bg-slate-900/85 text-slate-600 dark:text-slate-300 hover:text-pink-500"
          }`}
        >
          <Heart className={`h-4 w-4 ${isWishlisted ? "fill-current" : ""}`} />
        </button>

        {!product.in_stock && (
          <span className="absolute bottom-2 left-2 rounded-md bg-slate-900/80 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-white">
            Out of Stock
          </span>
        )}
      </div>

      {/* Metadata */}
      <div className="flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400 mb-1">
        <Link
          to={`/?brand=${encodeURIComponent(product.brand)}`}
          className="font-semibold uppercase tracking-wider truncate hover:text-indigo-600 dark:hover:text-indigo-400"
          title={`View all ${product.brand} products`}
        >
          {product.brand}
        </Link>
        <span className="shrink-0 rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-[10px]">
          {product.category}
        </span>
      </div>

      <Link
        to={`/product/${product.product_id}`}
        onClick={() => trackView(product, fromRecommendation)}
        className="text-sm font-semibold text-slate-900 dark:text-slate-100 line-clamp-2 hover:text-indigo-600 dark:hover:text-indigo-400 mb-2 min-h-[2.5rem]"
      >
        {product.title}
      </Link>

      {/* Rating & Price */}
      <div className="mt-auto pt-2 flex items-center justify-between gap-2 border-t border-slate-100 dark:border-slate-800/80">
        <div>
          <div className="flex items-center gap-1 text-amber-500 text-xs font-medium mb-0.5">
            <Star className="h-3.5 w-3.5 fill-current" />
            <span>{product.average_rating.toFixed(1)}</span>
            <span className="text-slate-400 dark:text-slate-500">({product.rating_number})</span>
          </div>
          <div className="text-base font-bold text-slate-900 dark:text-white">
            {formatINR(product.best_price ?? product.price)}
          </div>
          {product.best_platform && (
            <div className="text-[10px] font-semibold text-emerald-600 dark:text-emerald-400">
              Best on {product.best_platform}
              {product.max_price_gap ? ` · Gap ${formatINR(product.max_price_gap)}` : ""}
            </div>
          )}
        </div>

        <button
          type="button"
          disabled={!product.in_stock}
          onClick={() => addToCart(product, fromRecommendation)}
          className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold transition-all focus:outline-none focus:ring-2 focus:ring-indigo-500 ${
            product.in_stock
              ? "bg-indigo-600 text-white hover:bg-indigo-500 active:scale-95 shadow-sm"
              : "bg-slate-200 dark:bg-slate-800 text-slate-400 cursor-not-allowed"
          }`}
        >
          <ShoppingBag className="h-3.5 w-3.5" />
          <span>{product.in_stock ? "Add" : "Sold"}</span>
        </button>
      </div>
    </motion.article>
  );
};
