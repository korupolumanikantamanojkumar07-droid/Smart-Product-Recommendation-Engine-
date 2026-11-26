import React, { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Heart,
  LogIn,
  LogOut,
  Moon,
  Search,
  ShoppingBag,
  Sparkles,
  Sun,
  User as UserIcon,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import { formatINR } from "../utils/currency";
import { getCategoryPlaceholderDataUri } from "../utils/placeholder";

function useDebounce<T>(value: T, delay = 220): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(t);
  }, [value, delay]);
  return debounced;
}

interface Props {
  searchQuery: string;
  onSearchChange: (q: string) => void;
}

export const Navbar: React.FC<Props> = ({ searchQuery, onSearchChange }) => {
  const {
    user,
    darkMode,
    toggleDarkMode,
    cart,
    wishlist,
    setCartOpen,
    setWishlistOpen,
    signOut,
  } = useApp();

  const [focused, setFocused] = useState(false);
  const [profileMenu, setProfileMenu] = useState(false);
  const debounced = useDebounce(searchQuery, 200);
  const navigate = useNavigate();
  const boxRef = useRef<HTMLDivElement>(null);

  const { data: acData } = useQuery({
    queryKey: ["autocomplete", debounced],
    queryFn: () => api.autocomplete(debounced),
    enabled: debounced.trim().length >= 2,
    staleTime: 30_000,
  });

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) setFocused(false);
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setFocused(false);
    if (window.location.pathname !== "/") navigate("/");
    setTimeout(() => {
      document.getElementById("catalog-results")?.scrollIntoView({ behavior: "smooth", block: "start" });
    }, 60);
  };

  const cartCount = cart.reduce((acc, i) => acc + i.quantity, 0);

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200/80 dark:border-slate-800/80 bg-white/90 dark:bg-slate-950/90 backdrop-blur-xl">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
        {/* Brand */}
        <Link to="/" onClick={() => onSearchChange("")} className="flex items-center gap-2.5 shrink-0">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-pink-500 text-white shadow-glow">
            <Sparkles className="h-5 w-5" />
          </div>
          <div className="hidden sm:block">
            <div className="font-display text-lg font-extrabold tracking-tight text-slate-900 dark:text-white leading-none">
              Buy Smart
            </div>
            <div className="text-[10px] font-medium text-indigo-600 dark:text-indigo-400">
              Compare Amazon · Flipkart · Myntra · Ajio
            </div>
          </div>
        </Link>

        {/* Search + Autocomplete */}
        <div ref={boxRef} className="relative flex-1 max-w-xl">
          <form onSubmit={handleSearchSubmit} className="relative flex items-center">
            <Search className="pointer-events-none absolute left-3.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onFocus={() => setFocused(true)}
              onChange={(e) => {
                onSearchChange(e.target.value);
                setFocused(true);
                if (window.location.pathname !== "/") navigate("/");
              }}
              placeholder="Search laptops, headphones, Lodge cookware, skincare, shoes..."
              aria-label="Search products"
              className="w-full rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-100/80 dark:bg-slate-900 pl-10 pr-24 py-2 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white dark:focus:bg-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 transition"
            />
            {searchQuery && (
              <button
                type="button"
                aria-label="Clear search"
                onClick={() => {
                  onSearchChange("");
                  setFocused(false);
                }}
                className="absolute right-16 rounded-md p-1 text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
            <button
              type="submit"
              className="absolute right-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-indigo-500 transition"
            >
              Search
            </button>
          </form>

          {focused && debounced.trim().length >= 2 && (
            <div className="absolute left-0 right-0 mt-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-2xl overflow-hidden z-50">
              {(acData?.brand_matches?.length ?? 0) > 0 && (
                <div className="border-b border-slate-100 dark:border-slate-800 bg-indigo-50/50 dark:bg-indigo-950/30 px-4 py-2 flex flex-wrap items-center gap-1.5">
                  <span className="text-[11px] font-bold text-slate-500 uppercase mr-1">Brands:</span>
                  {acData!.brand_matches.map((b) => (
                    <button
                      key={b.brand}
                      type="button"
                      onClick={() => {
                        setFocused(false);
                        onSearchChange("");
                        navigate(`/?brand=${encodeURIComponent(b.brand)}`);
                        setTimeout(() => {
                          document.getElementById("catalog-results")?.scrollIntoView({ behavior: "smooth" });
                        }, 60);
                      }}
                      className="rounded-full bg-white dark:bg-slate-800 border border-indigo-200 dark:border-indigo-800 px-2.5 py-0.5 text-xs font-bold text-indigo-700 dark:text-indigo-300 hover:bg-indigo-600 hover:text-white transition"
                    >
                      {b.brand} ({b.count})
                    </button>
                  ))}
                </div>
              )}

              {(acData?.suggestions?.length ?? 0) > 0 ? (
                <>
                  {acData!.suggestions.map((s) => {
                    const imgSrc = !s.image_url || s.image_url.startsWith("/api/")
                      ? getCategoryPlaceholderDataUri(s.category)
                      : s.image_url;
                    return (
                      <button
                        key={s.product_id}
                        type="button"
                        onClick={() => {
                          setFocused(false);
                          navigate(`/product/${s.product_id}`);
                        }}
                        className="flex w-full items-center gap-3 px-4 py-2.5 text-left hover:bg-slate-50 dark:hover:bg-slate-800/70 transition"
                      >
                        <img
                          src={imgSrc}
                          alt=""
                          className="h-9 w-9 rounded-lg object-contain bg-slate-100 dark:bg-slate-800 p-1 shrink-0"
                        />
                        <div className="min-w-0 flex-1">
                          <div className="text-sm font-medium text-slate-900 dark:text-slate-100 truncate">
                            {s.title}
                          </div>
                          <div className="text-xs text-slate-500">
                            {s.brand ? `${s.brand} · ` : ""}{s.category}
                          </div>
                        </div>
                        <span className="text-sm font-semibold text-indigo-600 dark:text-indigo-400 shrink-0">
                          {formatINR(s.price)}
                        </span>
                      </button>
                    );
                  })}
                  <button
                    type="button"
                    onClick={handleSearchSubmit}
                    className="w-full border-t border-slate-100 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/60 px-4 py-2 text-xs font-bold text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-950/40 text-center"
                  >
                    See all results for &ldquo;{searchQuery}&rdquo; →
                  </button>
                </>
              ) : (acData?.brand_matches?.length ?? 0) === 0 ? (
                <div className="px-4 py-3 text-xs text-slate-500">
                  No matching suggestions — press Search to filter full catalog.
                </div>
              ) : null}
            </div>
          )}
        </div>

        {/* Actions */}
        <div className="flex items-center gap-1.5 sm:gap-2">
          <button
            type="button"
            onClick={toggleDarkMode}
            aria-label="Toggle dark mode"
            className="rounded-xl p-2 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition"
          >
            {darkMode ? <Sun className="h-4 w-4 text-amber-400" /> : <Moon className="h-4 w-4" />}
          </button>

          <button
            type="button"
            onClick={() => setWishlistOpen(true)}
            aria-label="Wishlist"
            className="relative rounded-xl p-2 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition"
          >
            <Heart className="h-4 w-4" />
            {wishlist.length > 0 && (
              <span className="absolute -top-0.5 -right-0.5 flex h-4 w-4 items-center justify-center rounded-full bg-pink-500 text-[10px] font-bold text-white">
                {wishlist.length}
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={() => setCartOpen(true)}
            aria-label="Shopping Bag"
            className="relative inline-flex items-center gap-1.5 rounded-xl bg-slate-900 dark:bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-slate-800 dark:hover:bg-indigo-500 transition"
          >
            <ShoppingBag className="h-4 w-4" />
            <span className="hidden sm:inline">Bag</span>
            <span className="rounded-full bg-white/20 px-1.5 py-0.2 text-[11px]">{cartCount}</span>
          </button>

          {/* User Profile Menu */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setProfileMenu((p) => !p)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-800 px-2.5 py-1.5 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800 transition"
            >
              <UserIcon className="h-4 w-4 text-indigo-500" />
              <span className="hidden lg:inline max-w-[100px] truncate">
                {user ? user.name : "Account"}
              </span>
            </button>

            {profileMenu && (
              <div className="absolute right-0 mt-2 w-64 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 shadow-2xl z-50">
                <div className="mb-2 border-b border-slate-100 dark:border-slate-800 pb-2">
                  <div className="text-[11px] font-semibold text-slate-400">
                    {user ? "Signed in as" : "Welcome to Buy Smart"}
                  </div>
                  <div className="text-sm font-bold text-slate-900 dark:text-white truncate">
                    {user ? user.name : "Guest Shopper"}
                  </div>
                  {user && <div className="text-[11px] text-slate-500 truncate">{user.email}</div>}
                </div>

                <button
                  type="button"
                  onClick={() => {
                    setProfileMenu(false);
                    setWishlistOpen(true);
                  }}
                  className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 mb-1"
                >
                  <Heart className="h-4 w-4 text-pink-500" /> My Wishlist ({wishlist.length})
                </button>

                {user ? (
                  <button
                    type="button"
                    onClick={() => {
                      setProfileMenu(false);
                      signOut();
                    }}
                    className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-xs font-semibold text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40"
                  >
                    <LogOut className="h-4 w-4" /> Sign Out
                  </button>
                ) : (
                  <Link
                    to="/auth"
                    onClick={() => setProfileMenu(false)}
                    className="flex w-full items-center gap-2 rounded-xl bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-500 justify-center mt-1"
                  >
                    <LogIn className="h-4 w-4" /> Sign In / Continue with Google
                  </Link>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
};
