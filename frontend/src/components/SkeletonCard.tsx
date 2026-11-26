import React from "react";

export const SkeletonCard: React.FC = () => (
  <div className="rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900 p-3.5 animate-pulse">
    <div className="aspect-square rounded-xl bg-slate-200 dark:bg-slate-800 mb-3" />
    <div className="h-3 w-20 bg-slate-200 dark:bg-slate-800 rounded mb-2" />
    <div className="h-4 w-full bg-slate-200 dark:bg-slate-800 rounded mb-1.5" />
    <div className="h-4 w-2/3 bg-slate-200 dark:bg-slate-800 rounded mb-3" />
    <div className="flex justify-between items-center">
      <div className="h-5 w-14 bg-slate-200 dark:bg-slate-800 rounded" />
      <div className="h-8 w-20 bg-slate-200 dark:bg-slate-800 rounded-lg" />
    </div>
  </div>
);
