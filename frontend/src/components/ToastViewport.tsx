import React from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AlertCircle, CheckCircle2, Info } from "lucide-react";
import { useApp } from "../context/AppContext";

export const ToastViewport: React.FC = () => {
  const { toasts } = useApp();

  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-sm pointer-events-none">
      <AnimatePresence>
        {toasts.map((t) => (
          <motion.div
            key={t.id}
            initial={{ opacity: 0, y: 16, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 12, scale: 0.95 }}
            className="pointer-events-auto flex items-start gap-2.5 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-slate-900/95 px-4 py-3 shadow-2xl backdrop-blur-md"
          >
            {t.tone === "success" ? (
              <CheckCircle2 className="h-5 w-5 text-emerald-500 shrink-0 mt-0.5" />
            ) : t.tone === "error" ? (
              <AlertCircle className="h-5 w-5 text-rose-500 shrink-0 mt-0.5" />
            ) : (
              <Info className="h-5 w-5 text-indigo-500 shrink-0 mt-0.5" />
            )}
            <div>
              <div className="text-xs font-bold text-slate-900 dark:text-white">{t.title}</div>
              {t.subtitle && <div className="text-[11px] text-slate-500 dark:text-slate-400">{t.subtitle}</div>}
            </div>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
};
