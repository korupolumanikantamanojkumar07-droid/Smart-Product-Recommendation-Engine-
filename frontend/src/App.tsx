import React, { Suspense, lazy, useState } from "react";
import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { CartAndWishlistDrawers } from "./components/CartDrawer";
import { Navbar } from "./components/Navbar";
import { ToastViewport } from "./components/ToastViewport";
import { AppProvider } from "./context/AppContext";

// Route-level code splitting
const HomePage = lazy(() => import("./pages/HomePage"));
const ProductDetailPage = lazy(() => import("./pages/ProductDetailPage"));
const AuthPage = lazy(() => import("./pages/AuthPage"));
const AnalyticsPage = lazy(() => import("./pages/AnalyticsPage"));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

const PageFallback = () => (
  <div className="mx-auto max-w-7xl px-4 py-16 text-center text-sm text-slate-400">Loading view...</div>
);

export const App: React.FC = () => {
  const [searchQuery, setSearchQuery] = useState("");

  return (
    <QueryClientProvider client={queryClient}>
      <AppProvider>
        <BrowserRouter basename={import.meta.env.BASE_URL}>
          <div className="min-h-screen flex flex-col bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
            <Navbar searchQuery={searchQuery} onSearchChange={setSearchQuery} />
            <main className="flex-1">
              <Suspense fallback={<PageFallback />}>
                <Routes>
                  <Route path="/" element={<HomePage searchQuery={searchQuery} />} />
                  <Route path="/product/:id" element={<ProductDetailPage />} />
                  <Route path="/auth" element={<AuthPage />} />
                  <Route path="/analytics" element={<AnalyticsPage />} />
                </Routes>
              </Suspense>
            </main>
            <footer className="border-t border-slate-200/70 dark:border-slate-800/80 bg-white/70 dark:bg-slate-950/70 py-5 px-4 text-xs text-slate-500">
              <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2">
                <span>© 2026 Buy Smart India · Multi-Store Price Comparison</span>
                <Link to="/analytics" className="hover:text-indigo-600 transition">
                  Store Analytics
                </Link>
              </div>
            </footer>
            <CartAndWishlistDrawers />
            <ToastViewport />
          </div>
        </BrowserRouter>
      </AppProvider>
    </QueryClientProvider>
  );
};

export default App;
