import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Award,
  Download,
  FileSpreadsheet,
  RefreshCw,
  ShoppingCart,
  TrendingUp,
  Users,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import { formatINR } from "../utils/currency";

const AnalyticsPage: React.FC = () => {
  const { pushToast } = useApp();
  const [retraining, setRetraining] = useState(false);
  const queryClient = useQueryClient();

  const { data: metrics, isLoading } = useQuery({
    queryKey: ["metrics"],
    queryFn: api.metrics,
    refetchInterval: 5000,
  });

  const { data: feedData } = useQuery({
    queryKey: ["activity-feed"],
    queryFn: () => api.activityFeed(30),
    refetchInterval: 2000,
  });

  const handleRetrain = async () => {
    setRetraining(true);
    try {
      const res = await api.retrainFromExcel();
      queryClient.invalidateQueries({ queryKey: ["recommend"] });
      queryClient.invalidateQueries({ queryKey: ["metrics"] });
      pushToast(
        "Models Updated from Excel!",
        res.loaded_events ? `Merged ${res.loaded_events} live events in ${res.elapsed_ms} ms` : res.message,
        "success"
      );
    } catch (e: any) {
      pushToast("Retrain failed", e.message, "error");
    } finally {
      setRetraining(false);
    }
  };

  if (isLoading || !metrics) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 space-y-6 animate-pulse">
        <div className="h-24 rounded-3xl bg-slate-200 dark:bg-slate-800" />
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-28 rounded-2xl bg-slate-200 dark:bg-slate-800" />
          ))}
        </div>
      </div>
    );
  }

  const comparison = metrics.evaluation?.comparison || [];
  const winner = metrics.evaluation?.winner || {};
  const live = feedData?.summary || metrics.live_excel || {};
  const funnel = [
    { stage: "Views & Clicks", count: live.funnel?.views ?? 0 },
    { stage: "Add to Cart", count: live.funnel?.add_to_cart ?? 0 },
    { stage: "Purchases", count: live.funnel?.purchases ?? 0 },
  ];
  const catTrends = (metrics.category_trends || []).slice(0, 8);
  const feed = feedData?.feed || metrics.recent_activity || [];

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 space-y-8">
      {/* Header Banner */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 rounded-3xl bg-gradient-to-r from-indigo-950 via-slate-900 to-indigo-900 p-6 text-white shadow-xl">
        <div>
          <div className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-indigo-200 mb-2">
            <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-400" />
            Real-Time Excel Storage: <code>data/logs/activity_log.xlsx</code> ({live.excel_size_kb ?? 0} KB)
          </div>
          <h1 className="font-display text-2xl sm:text-3xl font-extrabold">
            Buy Smart — ML Analytics & Live Excel Telemetry
          </h1>
          <p className="text-xs sm:text-sm text-indigo-200 mt-1">
            Offline benchmark metrics on Amazon Multi-Category 2023 (INR ₹) paired with live storefront & price comparison telemetry.
          </p>
        </div>

        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            disabled={retraining}
            onClick={handleRetrain}
            className="inline-flex items-center gap-2 rounded-xl bg-white/15 hover:bg-white/25 px-4 py-2.5 text-xs font-bold text-white transition"
          >
            <RefreshCw className={`h-4 w-4 ${retraining ? "animate-spin" : ""}`} />
            Retrain from Excel
          </button>
          <a
            href={api.exportExcelUrl}
            download="activity_log.xlsx"
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 hover:bg-emerald-400 px-4 py-2.5 text-xs font-bold text-slate-950 shadow-lg transition"
          >
            <Download className="h-4 w-4" />
            Export / Download Excel
          </a>
        </div>
      </div>

      {/* Live KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-soft">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Registered Users</span>
            <Users className="h-4 w-4 text-indigo-500" />
          </div>
          <div className="mt-2 text-2xl font-extrabold">{live.users ?? 0}</div>
          <div className="text-[11px] text-slate-400">{live.sign_ins ?? 0} sign-in events logged</div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-soft">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Live Interactions</span>
            <Activity className="h-4 w-4 text-pink-500" />
          </div>
          <div className="mt-2 text-2xl font-extrabold">{live.interactions ?? 0}</div>
          <div className="text-[11px] text-slate-400">{live.recommendations_logged ?? 0} rec impressions</div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-soft">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Orders & Revenue</span>
            <ShoppingCart className="h-4 w-4 text-emerald-500" />
          </div>
          <div className="mt-2 text-2xl font-extrabold">{formatINR(live.revenue ?? 0)}</div>
          <div className="text-[11px] text-slate-400">{live.orders ?? 0} orders saved to Excel</div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-soft">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Winning Model</span>
            <Award className="h-4 w-4 text-amber-500" />
          </div>
          <div className="mt-2 text-2xl font-extrabold uppercase text-indigo-600 dark:text-indigo-400">
            {winner.model || "Hybrid"}
          </div>
          <div className="text-[11px] text-slate-400">
            NDCG@10: {winner["ndcg@10"] ?? "-"} | HitRate: {winner["hit_rate@10"] ?? "-"}
          </div>
        </div>
      </div>

      {/* Model Comparison Charts */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-soft">
          <h2 className="font-display text-base font-bold mb-4 flex items-center gap-2">
            <TrendingUp className="h-4 w-4 text-indigo-500" />
            Ranking Accuracy (NDCG@10, HitRate@10, Recall@10)
          </h2>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={comparison}>
                <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                <XAxis dataKey="model" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="ndcg@10" fill="#6366f1" radius={[4, 4, 0, 0]} />
                <Bar dataKey="hit_rate@10" fill="#ec4899" radius={[4, 4, 0, 0]} />
                <Bar dataKey="recall@10" fill="#14b8a6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-soft">
          <h2 className="font-display text-base font-bold mb-4">
            Catalog Coverage & Intra-List Diversity (@10)
          </h2>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={comparison}>
                <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                <XAxis dataKey="model" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="coverage@10" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
                <Bar dataKey="diversity@10" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Funnel + Category Trends */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-soft">
          <h2 className="font-display text-base font-bold mb-4">Live Behavior Funnel (View → Cart → Purchase)</h2>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={funnel} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                <XAxis type="number" tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="stage" width={110} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#10b981" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-soft">
          <h2 className="font-display text-base font-bold mb-4">Category Trends (Catalog Volume)</h2>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={catTrends}>
                <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                <XAxis dataKey="category" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="products" fill="#6366f1" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Full Comparison Table */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-soft overflow-x-auto">
        <h2 className="font-display text-base font-bold mb-3">Offline Model Evaluation Table</h2>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
              <th className="py-2 pr-4">Model</th>
              <th className="py-2 pr-4">Precision@10</th>
              <th className="py-2 pr-4">Recall@10</th>
              <th className="py-2 pr-4">MAP@10</th>
              <th className="py-2 pr-4">NDCG@10</th>
              <th className="py-2 pr-4">HitRate@10</th>
              <th className="py-2 pr-4">Coverage</th>
              <th className="py-2 pr-4">Diversity</th>
              <th className="py-2 pr-4">Novelty</th>
            </tr>
          </thead>
          <tbody>
            {comparison.map((row: any) => (
              <tr key={row.model} className="border-b border-slate-100 dark:border-slate-800/60">
                <td className="py-2.5 pr-4 font-bold uppercase text-indigo-600 dark:text-indigo-400">{row.model}</td>
                <td className="py-2.5 pr-4">{row["precision@10"]}</td>
                <td className="py-2.5 pr-4">{row["recall@10"]}</td>
                <td className="py-2.5 pr-4">{row["map@10"]}</td>
                <td className="py-2.5 pr-4 font-semibold">{row["ndcg@10"]}</td>
                <td className="py-2.5 pr-4">{row["hit_rate@10"]}</td>
                <td className="py-2.5 pr-4">{row["coverage@10"]}</td>
                <td className="py-2.5 pr-4">{row["diversity@10"]}</td>
                <td className="py-2.5 pr-4">{row["novelty@10"]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Live Excel Activity Feed */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-soft">
        <div className="flex items-center justify-between mb-3">
          <h2 className="font-display text-base font-bold flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-500 animate-pulse" />
            Live Excel Activity Feed (Mirrors <code>activity_log.xlsx</code>)
          </h2>
          <span className="text-xs text-slate-400">Auto-refreshes every 2s</span>
        </div>
        <div className="max-h-72 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800">
          {feed.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-400">
              No live activity yet — browse products, sign in, or add items to bag to watch rows stream into Excel!
            </div>
          ) : (
            feed.map((ev: any, i: number) => (
              <div key={i} className="flex items-center justify-between gap-3 py-2.5 text-xs">
                <div className="flex items-center gap-2.5 min-w-0">
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                      ev.category === "Auth"
                        ? "bg-indigo-100 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300"
                        : ev.category === "Order"
                        ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300"
                        : "bg-pink-100 text-pink-700 dark:bg-pink-950 dark:text-pink-300"
                    }`}
                  >
                    {ev.category}
                  </span>
                  <span className="font-semibold text-slate-800 dark:text-slate-200">{ev.action}</span>
                  <span className="text-slate-500 truncate">
                    user <code>{ev.user_id}</code> → {ev.detail}
                  </span>
                </div>
                <span className="shrink-0 text-[11px] text-slate-400">
                  {ev.timestamp ? new Date(ev.timestamp).toLocaleTimeString() : ""}
                </span>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};

export default AnalyticsPage;
