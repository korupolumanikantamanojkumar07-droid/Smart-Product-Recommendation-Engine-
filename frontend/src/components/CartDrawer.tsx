import React, { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowLeft,
  CheckCircle2,
  ExternalLink,
  Heart,
  Minus,
  Plus,
  ShoppingBag,
  Trash2,
  X,
} from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import { formatINR } from "../utils/currency";

export const CartAndWishlistDrawers: React.FC = () => {
  const {
    activeUserId,
    sessionId,
    cart,
    wishlist,
    cartOpen,
    setCartOpen,
    wishlistOpen,
    setWishlistOpen,
    removeFromCart,
    updateCartQty,
    clearCart,
    addToCart,
    toggleWishlist,
    pushToast,
  } = useApp();

  const [step, setStep] = useState<"bag" | "choose-app">("bag");
  const [loadingApps, setLoadingApps] = useState(false);
  const [appOptions, setAppOptions] = useState<
    Array<{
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
    }>
  >([]);
  const [chosenAppLinks, setChosenAppLinks] = useState<{
    platform_name: string;
    total: number;
    links: Array<{ product_id: string; title: string; price: number; quantity: number; url: string }>;
  } | null>(null);
  const queryClient = useQueryClient();

  const subtotal = cart.reduce((acc, i) => acc + i.product.price * i.quantity, 0);

  const openAppChooser = async () => {
    if (cart.length === 0) return;
    setLoadingApps(true);
    try {
      const res = await api.compareCart(
        cart.map((c) => ({
          product_id: c.product.product_id,
          quantity: c.quantity,
          price: c.product.price,
        }))
      );
      setAppOptions(res.platforms);
      setStep("choose-app");
    } catch (e: any) {
      pushToast("Could not load shopping apps", e.message, "error");
    } finally {
      setLoadingApps(false);
    }
  };

  const continueOnApp = async (platform: (typeof appOptions)[0]) => {
    try {
      await api.checkout({
        user_id: activeUserId,
        session_id: sessionId,
        items: platform.item_links.map((it) => ({
          product_id: it.product_id,
          quantity: it.quantity,
          price: it.price,
        })),
      });
      queryClient.invalidateQueries({ queryKey: ["recommend"] });
    } catch {
      // Do not block customer redirect if telemetry fails
    }

    setChosenAppLinks({
      platform_name: platform.platform_name,
      total: platform.total,
      links: platform.item_links,
    });
    clearCart();
    setStep("bag");
    window.open(platform.checkout_url, "_blank", "noopener,noreferrer");
    pushToast(`Continuing on ${platform.platform_name}`, "Opening store in a new tab", "success");
  };

  return (
    <>
      <AnimatePresence>
        {cartOpen && (
          <div className="fixed inset-0 z-50 flex justify-end">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => {
                setCartOpen(false);
                setStep("bag");
              }}
              className="fixed inset-0 bg-slate-950/50 backdrop-blur-sm"
            />
            <motion.aside
              initial={{ x: "100%" }}
              animate={{ x: 0 }}
              exit={{ x: "100%" }}
              transition={{ type: "spring", damping: 28, stiffness: 280 }}
              className="relative z-10 flex h-full w-full max-w-md flex-col bg-white dark:bg-slate-900 shadow-2xl"
            >
              <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-800 px-5 py-4">
                <div className="flex items-center gap-2 font-display font-bold text-lg">
                  {step === "choose-app" ? (
                    <button
                      type="button"
                      onClick={() => setStep("bag")}
                      className="rounded-lg p-1 hover:bg-slate-100 dark:hover:bg-slate-800"
                    >
                      <ArrowLeft className="h-4 w-4" />
                    </button>
                  ) : (
                    <ShoppingBag className="h-5 w-5 text-indigo-500" />
                  )}
                  <span>
                    {step === "choose-app"
                      ? "Choose Shopping App"
                      : `Shopping Bag (${cart.reduce((a, b) => a + b.quantity, 0)})`}
                  </span>
                </div>
                <button
                  onClick={() => {
                    setCartOpen(false);
                    setStep("bag");
                  }}
                  className="rounded-lg p-1.5 hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>

              <div className="flex-1 overflow-y-auto p-5 space-y-4">
                {step === "choose-app" ? (
                  <div className="space-y-3">
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      Which shopping app would you like to continue your checkout with? Compare your bag total across each platform:
                    </p>
                    {appOptions.map((opt) => (
                      <div
                        key={opt.platform_id}
                        className={`rounded-2xl border p-4 transition ${
                          opt.is_best
                            ? "border-emerald-400 bg-emerald-50/70 dark:bg-emerald-950/30"
                            : "border-slate-200 dark:border-slate-800"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2 mb-1">
                          <div className="flex items-center gap-2">
                            <span
                              className="h-3 w-3 rounded-full"
                              style={{ backgroundColor: opt.color }}
                            />
                            <span className="font-bold text-sm">{opt.platform_name}</span>
                            {opt.is_best && (
                              <span className="rounded-full bg-emerald-600 px-2 py-0.5 text-[10px] font-bold text-white">
                                LOWEST BAG TOTAL
                              </span>
                            )}
                          </div>
                          <span className="font-extrabold text-base">{formatINR(opt.total)}</span>
                        </div>
                        <div className="flex items-center justify-between text-[11px] text-slate-500 mb-3">
                          <span>{opt.delivery}</span>
                          {opt.is_best ? (
                            <span className="text-emerald-600 font-semibold">
                              Save {formatINR(opt.savings_vs_highest)}
                            </span>
                          ) : (
                            <span className="text-rose-500">+{formatINR(opt.gap_from_best)} more</span>
                          )}
                        </div>
                        <button
                          type="button"
                          onClick={() => continueOnApp(opt)}
                          className={`flex w-full items-center justify-center gap-2 rounded-xl py-2.5 text-xs font-bold transition ${
                            opt.is_best
                              ? "bg-emerald-600 text-white hover:bg-emerald-500"
                              : "bg-slate-900 dark:bg-indigo-600 text-white hover:opacity-90"
                          }`}
                        >
                          <span>Continue on {opt.platform_name}</span>
                          <ExternalLink className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                ) : (
                  <>
                    {chosenAppLinks && cart.length === 0 && (
                      <div className="rounded-2xl border border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-950/40 p-4 space-y-2.5">
                        <div className="flex items-center gap-2 text-emerald-800 dark:text-emerald-200 font-bold text-sm">
                          <CheckCircle2 className="h-5 w-5 text-emerald-500 shrink-0" />
                          Continuing on {chosenAppLinks.platform_name} ({formatINR(chosenAppLinks.total)})
                        </div>
                        <p className="text-xs text-emerald-700 dark:text-emerald-300">
                          Quick links to open each item from your bag on {chosenAppLinks.platform_name}:
                        </p>
                        <div className="space-y-1.5">
                          {chosenAppLinks.links.map((l) => (
                            <a
                              key={l.product_id}
                              href={l.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="flex items-center justify-between gap-2 rounded-xl bg-white/80 dark:bg-slate-900/70 px-3 py-2 text-xs font-semibold hover:bg-white transition"
                            >
                              <span className="truncate">{l.title} (×{l.quantity})</span>
                              <span className="inline-flex items-center gap-1 text-indigo-600 shrink-0">
                                {formatINR(l.price)} <ExternalLink className="h-3 w-3" />
                              </span>
                            </a>
                          ))}
                        </div>
                      </div>
                    )}

                    {cart.length === 0 && !chosenAppLinks ? (
                      <div className="py-16 text-center text-slate-500 text-sm">
                        Your shopping bag is empty. Add products to compare bag totals across Amazon, Flipkart, Myntra, AJIO &amp; Meesho!
                      </div>
                    ) : (
                      cart.map(({ product, quantity }) => (
                        <div
                          key={product.product_id}
                          className="flex gap-3 rounded-xl border border-slate-200/80 dark:border-slate-800 p-3"
                        >
                          <img
                            src={product.image_url}
                            alt={product.title}
                            className="h-16 w-16 rounded-lg object-contain bg-slate-100 dark:bg-slate-800 p-1"
                          />
                          <div className="flex-1 min-w-0">
                            <div className="text-sm font-semibold truncate">{product.title}</div>
                            <div className="text-xs text-slate-500 mb-2">{formatINR(product.price)}</div>
                            <div className="flex items-center gap-2">
                              <button
                                onClick={() => updateCartQty(product.product_id, quantity - 1)}
                                className="rounded-md border border-slate-200 dark:border-slate-700 p-1 hover:bg-slate-100 dark:hover:bg-slate-800"
                              >
                                <Minus className="h-3 w-3" />
                              </button>
                              <span className="text-xs font-semibold w-5 text-center">{quantity}</span>
                              <button
                                onClick={() => updateCartQty(product.product_id, quantity + 1)}
                                className="rounded-md border border-slate-200 dark:border-slate-700 p-1 hover:bg-slate-100 dark:hover:bg-slate-800"
                              >
                                <Plus className="h-3 w-3" />
                              </button>
                              <button
                                onClick={() => removeFromCart(product.product_id)}
                                className="ml-auto text-rose-500 hover:text-rose-600 p-1"
                                aria-label="Remove item"
                              >
                                <Trash2 className="h-4 w-4" />
                              </button>
                            </div>
                          </div>
                        </div>
                      ))
                    )}
                  </>
                )}
              </div>

              {cart.length > 0 && step === "bag" && (
                <div className="border-t border-slate-200 dark:border-slate-800 p-5 space-y-3">
                  <div className="flex justify-between text-base font-bold">
                    <span>Estimated Bag Total</span>
                    <span>{formatINR(subtotal)}</span>
                  </div>
                  <button
                    disabled={loadingApps}
                    onClick={openAppChooser}
                    className="w-full rounded-xl bg-gradient-to-r from-indigo-600 to-pink-600 py-3 text-sm font-bold text-white shadow-glow hover:opacity-95 disabled:opacity-60 transition"
                  >
                    {loadingApps ? "Comparing Shopping Apps..." : "Proceed to Checkout →"}
                  </button>
                </div>
              )}
            </motion.aside>
          </div>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {wishlistOpen && (
          <div className="fixed inset-0 z-50 flex justify-end">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setWishlistOpen(false)}
              className="fixed inset-0 bg-slate-950/50 backdrop-blur-sm"
            />
            <motion.aside
              initial={{ x: "100%" }}
              animate={{ x: 0 }}
              exit={{ x: "100%" }}
              transition={{ type: "spring", damping: 28, stiffness: 280 }}
              className="relative z-10 flex h-full w-full max-w-md flex-col bg-white dark:bg-slate-900 shadow-2xl"
            >
              <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-800 px-5 py-4">
                <div className="flex items-center gap-2 font-display font-bold text-lg">
                  <Heart className="h-5 w-5 text-pink-500 fill-current" />
                  <span>Wishlist ({wishlist.length})</span>
                </div>
                <button
                  onClick={() => setWishlistOpen(false)}
                  className="rounded-lg p-1.5 hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
              <div className="flex-1 overflow-y-auto p-5 space-y-3">
                {wishlist.length === 0 ? (
                  <div className="py-16 text-center text-slate-500 text-sm">
                    No saved favorites yet. Tap the heart icon on any product!
                  </div>
                ) : (
                  wishlist.map((product) => (
                    <div
                      key={product.product_id}
                      className="flex items-center gap-3 rounded-xl border border-slate-200/80 dark:border-slate-800 p-3"
                    >
                      <img
                        src={product.image_url}
                        alt={product.title}
                        className="h-14 w-14 rounded-lg object-contain bg-slate-100 dark:bg-slate-800 p-1"
                      />
                      <div className="flex-1 min-w-0">
                        <div className="text-sm font-semibold truncate">{product.title}</div>
                        <div className="text-xs text-indigo-600 dark:text-indigo-400 font-bold">
                          {formatINR(product.price)}
                        </div>
                      </div>
                      <button
                        onClick={() => {
                          addToCart(product);
                          toggleWishlist(product);
                        }}
                        className="rounded-lg bg-indigo-600 px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500"
                      >
                        Move to Bag
                      </button>
                    </div>
                  ))
                )}
              </div>
            </motion.aside>
          </div>
        )}
      </AnimatePresence>
    </>
  );
};
