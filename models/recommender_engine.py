"""High-speed in-memory serving engine (<100ms) with joblib persistence and live updates."""

from __future__ import annotations

from collections import OrderedDict
from pathlib import Path
import threading
import time
from typing import Any

import joblib
import numpy as np
import pandas as pd

from config_loader import load_config, resolve_path
from models.als_model import ALSRecommender
from models.base import IndexMappings, build_mappings, normalize_scores
from models.collaborative import ItemKNNRecommender, UserKNNRecommender
from models.content_based import ContentBasedRecommender
from models.hybrid import HybridRecommender
from models.ncf import NCFRecommender
from models.popularity import PopularityRecommender
from models.pricing import get_platform_comparison


class RecommenderEngine:
    """In-memory recommendation orchestrator with TTL/LRU cache and live Excel reload."""

    def __init__(self) -> None:
        self.cfg = load_config()
        self.artifacts_dir = resolve_path(self.cfg["models"]["artifacts_dir"])
        self.processed_dir = resolve_path(self.cfg["dataset"]["processed_dir"])
        self._lock = threading.RLock()

        self.mappings: IndexMappings | None = None
        self.products_df: pd.DataFrame = pd.DataFrame()
        self.product_lookup: dict[str, dict[str, Any]] = {}
        self.in_stock_mask: np.ndarray = np.array([], dtype=bool)
        self.models: dict[str, Any] = {}

        # Live interaction store per user: user_id -> {product_id: cumulative_weight}
        self.live_user_weights: dict[str, dict[str, float]] = {}
        self.live_purchased: dict[str, set[str]] = {}
        self.live_recent_items: dict[str, list[str]] = {}
        self.train_purchased: dict[str, set[int]] = {}

        # Lightweight LRU cache for /recommend & /similar responses
        self._rec_cache: OrderedDict[tuple[Any, ...], list[dict[str, Any]]] = OrderedDict()
        self._sim_cache: OrderedDict[tuple[str, int], list[dict[str, Any]]] = OrderedDict()
        self._cache_max = 512

    def load_or_train(self) -> None:
        """Load precomputed joblib models and Parquet catalog into memory (train if missing)."""
        bundle_path = self.artifacts_dir / "recommender_bundle.joblib"
        products_path = self.processed_dir / "products.parquet"
        if not bundle_path.exists() or not products_path.exists():
            raise FileNotFoundError(
                "Trained model bundle or processed catalog missing. Run `make pipeline` first."
            )

        t0 = time.perf_counter()
        bundle = joblib.load(bundle_path)
        self.products_df = pd.read_parquet(products_path)

        with self._lock:
            self.mappings = bundle["mappings"]
            self.models = {
                "popularity": bundle["popularity"],
                "content": bundle["content"],
                "item_knn": bundle["item_knn"],
                "user_knn": bundle["user_knn"],
                "als": bundle["als"],
                "ncf": bundle["ncf"],
                "hybrid": bundle["hybrid"],
            }
            self.product_lookup = {
                str(row["product_id"]): row
                for row in self.products_df.to_dict(orient="records")
            }
            self.in_stock_mask = self.mappings.item_meta_df["in_stock"].to_numpy(dtype=bool)

            # Precompute historical seen/purchased item indices per training user
            self.train_purchased = {}
            R = self.mappings.user_item_csr
            for uid, uidx in self.mappings.user2idx.items():
                self.train_purchased[uid] = set(R[uidx].indices.tolist())

            self._rec_cache.clear()
            self._sim_cache.clear()

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        print(f"[engine] Loaded all models & FAISS indices into memory in {elapsed_ms:.1f} ms")

    def record_live_interaction(
        self,
        user_id: str,
        product_id: str,
        event_type: str,
        value: float | None = None,
    ) -> None:
        """Update in-memory user profile immediately and invalidate that user's cache."""
        weights_cfg = self.cfg["implicit_weights"]
        if value is not None and event_type == "rating":
            delta = float(value)
        else:
            delta = float(weights_cfg.get(event_type, 1.0))

        with self._lock:
            u_map = self.live_user_weights.setdefault(user_id, {})
            u_map[product_id] = max(0.0, u_map.get(product_id, 0.0) + delta)

            recent = self.live_recent_items.setdefault(user_id, [])
            if product_id in recent:
                recent.remove(product_id)
            recent.insert(0, product_id)
            if len(recent) > 15:
                recent.pop()

            if event_type == "purchase":
                self.live_purchased.setdefault(user_id, set()).add(product_id)

            # Invalidate cached recommendations for this user
            keys_to_drop = [k for k in self._rec_cache if k[0] == user_id]
            for k in keys_to_drop:
                self._rec_cache.pop(k, None)

    def reload_from_excel(self, excel_path: Path | None = None) -> dict[str, Any]:
        """Reload live interactions from activity_log.xlsx and re-fit fast CF/Popularity models."""
        import openpyxl

        path = excel_path or resolve_path(self.cfg["excel_logger"]["excel_path"])
        if not path.exists():
            return {"status": "skipped", "reason": "Excel log file does not exist yet"}

        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        extra_rows: list[dict[str, Any]] = []
        if "Interactions" in wb.sheetnames:
            ws = wb["Interactions"]
            rows_iter = ws.iter_rows(values_only=True)
            headers = next(rows_iter, None)
            if headers:
                h_idx = {str(h): i for i, h in enumerate(headers) if h is not None}
                for row in rows_iter:
                    uid = row[h_idx["user_id"]] if "user_id" in h_idx else None
                    pid = row[h_idx["product_id"]] if "product_id" in h_idx else None
                    etype = row[h_idx["event_type"]] if "event_type" in h_idx else "view"
                    val = row[h_idx["value"]] if "value" in h_idx else 1.0
                    if uid and pid:
                        extra_rows.append(
                            {
                                "user_id": str(uid),
                                "product_id": str(pid),
                                "event_type": str(etype),
                                "value": float(val or 1.0),
                            }
                        )
        wb.close()

        if not extra_rows:
            return {"status": "ok", "loaded_events": 0, "message": "No live interactions in Excel yet"}

        # Update live user weights and also optionally retrain collaborative models with merged train + Excel
        train_df = pd.read_parquet(self.processed_dir / "train.parquet")
        now_ts = int(time.time())
        excel_df = pd.DataFrame(
            [
                {
                    "user_id": r["user_id"],
                    "product_id": r["product_id"],
                    "rating": min(5.0, max(1.0, r["value"])),
                    "timestamp": now_ts,
                    "verified_purchase": r["event_type"] == "purchase",
                    "helpful_vote": 0,
                    "implicit_weight": max(0.25, r["value"]),
                    "is_positive": r["value"] >= 1.0,
                }
                for r in extra_rows
            ]
        )
        merged_train = pd.concat([train_df, excel_df], ignore_index=True)
        merged_train = (
            merged_train.groupby(["user_id", "product_id"], as_index=False)
            .agg(
                {
                    "rating": "max",
                    "timestamp": "max",
                    "verified_purchase": "max",
                    "helpful_vote": "max",
                    "implicit_weight": "sum",
                    "is_positive": "max",
                }
            )
        )

        new_mappings = build_mappings(merged_train, self.products_df)
        m_cfg = self.cfg["models"]
        pop = PopularityRecommender(**m_cfg["popularity"]).fit(merged_train, new_mappings)
        item_knn = ItemKNNRecommender(
            k=m_cfg["knn"]["item_k"], shrinkage=m_cfg["knn"]["shrinkage"]
        ).fit(new_mappings)
        user_knn = UserKNNRecommender(
            k=m_cfg["knn"]["user_k"], shrinkage=m_cfg["knn"]["shrinkage"]
        ).fit(new_mappings)
        als = ALSRecommender(**m_cfg["als"]).fit(new_mappings)

        with self._lock:
            content = self.models["content"]
            content.mappings = new_mappings
            ncf = self.models["ncf"]
            hybrid = HybridRecommender(
                popularity=pop,
                content=content,
                item_knn=item_knn,
                als=als,
                mappings=new_mappings,
                **m_cfg["hybrid"],
            )
            self.mappings = new_mappings
            self.models.update(
                {
                    "popularity": pop,
                    "item_knn": item_knn,
                    "user_knn": user_knn,
                    "als": als,
                    "ncf": ncf,
                    "hybrid": hybrid,
                }
            )
            self.live_user_weights.clear()
            for r in extra_rows:
                self.record_live_interaction(r["user_id"], r["product_id"], r["event_type"], r["value"])
            self._rec_cache.clear()
            self._sim_cache.clear()

        return {
            "status": "retrained",
            "loaded_events": len(extra_rows),
            "total_users": new_mappings.n_users,
            "total_items": new_mappings.n_items,
        }

    def _build_reason(
        self,
        model_name: str,
        item_idx: int,
        user_id: str,
        components: dict[str, np.ndarray] | None,
    ) -> tuple[str, str]:
        """Generate human-readable recommendation badge and explanation."""
        assert self.mappings is not None
        meta_row = self.mappings.item_meta_df.iloc[item_idx]
        cat = str(meta_row["category"])

        recent = self.live_recent_items.get(user_id, [])
        if recent and model_name in {"content", "hybrid", "item_knn"}:
            seed_pid = recent[0]
            seed_info = self.product_lookup.get(seed_pid)
            if seed_info:
                short_title = str(seed_info["title"])[:28].rstrip()
                return f"Because you viewed {short_title}...", "behavior"

        if model_name == "popularity":
            return f"Popular in {cat}", "trending"

        if components is not None:
            c_als = float(components["als"][item_idx]) if components["als"].size else 0.0
            c_cnt = float(components["content"][item_idx]) if components["content"].size else 0.0
            c_knn = float(components["item_knn"][item_idx]) if components["item_knn"].size else 0.0
            if c_als == 0 and c_cnt == 0 and c_knn == 0:
                return f"Trending in {cat}", "trending"
            if c_cnt >= max(c_als, c_knn):
                return f"Matches your {cat} taste", "content"
            if c_knn >= c_als:
                return "Customers also bought", "collaborative"
            return "Personalized for your profile", "hybrid"

        if model_name == "content":
            return f"Similar to your {cat} picks", "content"
        if model_name in {"item_knn", "user_knn"}:
            return "Customers also bought", "collaborative"
        if model_name in {"als", "ncf"}:
            return "Top latent profile match", "collaborative"
        return f"Popular in {cat}", "trending"

    def recommend(
        self,
        user_id: str,
        k: int = 10,
        model_name: str = "hybrid",
        category: str | None = None,
        exclude_purchased: bool = True,
        refresh_seed: int = 0,
        exclude_ids: set[str] | None = None,
    ) -> tuple[list[dict[str, Any]], float]:
        """Return top-K in-stock recommendations and latency in milliseconds."""
        t0 = time.perf_counter()
        if self.mappings is None:
            raise RuntimeError("RecommenderEngine not initialized")

        model_key = model_name.lower()
        if model_key not in self.models:
            model_key = "hybrid"

        use_cache = refresh_seed == 0 and not exclude_ids
        cache_key = (user_id, k, model_key, category or "", exclude_purchased)
        with self._lock:
            if use_cache and cache_key in self._rec_cache:
                self._rec_cache.move_to_end(cache_key)
                elapsed = (time.perf_counter() - t0) * 1000.0
                return self._rec_cache[cache_key], round(elapsed, 2)

            live_hist = self.live_user_weights.get(user_id)
            components: dict[str, np.ndarray] | None = None
            if model_key == "hybrid":
                components = self.models["hybrid"].score_components(user_id, live_hist)
                scores = components["total"].copy()
            else:
                scores = self.models[model_key].score_all_items(user_id, live_hist).copy()

            # Cold-start / empty history fallback to Popularity
            if scores.size == 0 or float(np.max(scores)) <= 0.0:
                scores = self.models["popularity"].score_all_items(user_id, live_hist).copy()

            # Mask out-of-stock items
            scores[~self.in_stock_mask] = -1.0

            # Mask optional category filter
            if category and category.lower() != "all":
                cat_mask = (self.mappings.item_meta_df["category"].str.lower() == category.lower()).to_numpy()
                scores[~cat_mask] = -1.0

            # Exclude already purchased / historical items
            if exclude_purchased:
                for iidx in self.train_purchased.get(user_id, ()):
                    scores[iidx] = -1.0
                for pid in self.live_purchased.get(user_id, ()):
                    iidx = self.mappings.item2idx.get(pid)
                    if iidx is not None:
                        scores[iidx] = -1.0

            # Exclude previously shown items on refresh so user gets fresh products
            if exclude_ids:
                for pid in exclude_ids:
                    iidx = self.mappings.item2idx.get(pid)
                    if iidx is not None:
                        scores[iidx] = -1.0

            valid_count = int(np.sum(scores > -0.5))
            if valid_count <= 0 and exclude_ids:
                # If all category items were seen, gracefully reset exclusion
                return self.recommend(
                    user_id=user_id,
                    k=k,
                    model_name=model_key,
                    category=category,
                    exclude_purchased=exclude_purchased,
                    refresh_seed=refresh_seed,
                    exclude_ids=None,
                )

            pool_size = min(max(k * 4, k) if refresh_seed > 0 else k, valid_count)
            if pool_size <= 0:
                return [], round((time.perf_counter() - t0) * 1000.0, 2)

            top_indices = np.argpartition(scores, -pool_size)[-pool_size:]
            top_indices = top_indices[np.argsort(scores[top_indices])[::-1]]

            if refresh_seed > 0 and len(top_indices) > k:
                rng = np.random.default_rng(refresh_seed)
                chosen = rng.choice(top_indices, size=k, replace=False)
                top_indices = chosen[np.argsort(scores[chosen])[::-1]]
            else:
                top_indices = top_indices[:k]

            max_s = float(scores[top_indices[0]]) if len(top_indices) else 1.0
            max_s = max(max_s, 1e-6)

            results: list[dict[str, Any]] = []
            for rank, iidx in enumerate(top_indices, start=1):
                pid = self.mappings.idx2item[int(iidx)]
                prod = self.product_lookup[pid]
                raw_score = float(scores[iidx])
                match_pct = int(np.clip(round(68 + 31 * (raw_score / max_s)), 65, 99))
                reason, reason_type = self._build_reason(model_key, int(iidx), user_id, components)
                cmp_summary = get_platform_comparison(
                    pid,
                    str(prod["title"]),
                    float(prod["price"]),
                    str(prod.get("brand", "")),
                    str(prod.get("category", "")),
                    str(prod.get("source_platform", "")),
                    str(prod.get("direct_url", "")),
                )
                results.append(
                    {
                        **prod,
                        "best_platform": cmp_summary["best_platform"],
                        "best_price": cmp_summary["best_price"],
                        "max_price_gap": cmp_summary["max_price_gap"],
                        "original_url": cmp_summary["best_url"],
                        "rank": rank,
                        "score": round(raw_score, 4),
                        "match_pct": match_pct,
                        "reason": reason,
                        "reason_type": reason_type,
                        "model_used": model_key,
                    }
                )

            if use_cache:
                self._rec_cache[cache_key] = results
                if len(self._rec_cache) > self._cache_max:
                    self._rec_cache.popitem(last=False)

        elapsed = (time.perf_counter() - t0) * 1000.0
        return results, round(elapsed, 2)

    def similar_products(self, product_id: str, k: int = 8) -> dict[str, list[dict[str, Any]]]:
        """Return both content-similar products (FAISS) and co-bought collaborative products."""
        if self.mappings is None or product_id not in self.mappings.item2idx:
            return {"similar": [], "also_bought": []}

        iidx = self.mappings.item2idx[product_id]
        content_model: ContentBasedRecommender = self.models["content"]
        knn_model: ItemKNNRecommender = self.models["item_knn"]
        als_model: ALSRecommender = self.models["als"]

        sim_pairs = content_model.similar_items(iidx, k=k * 2)
        bought_pairs = knn_model.similar_items(iidx, k=k * 2)
        if len(bought_pairs) < k:
            bought_pairs = bought_pairs + als_model.similar_items(iidx, k=k * 2)

        def hydrate(pairs: list[tuple[int, float]], badge: str) -> list[dict[str, Any]]:
            out: list[dict[str, Any]] = []
            seen: set[int] = {iidx}
            for idx, sc in pairs:
                if idx in seen or not self.in_stock_mask[idx]:
                    continue
                seen.add(idx)
                pid = self.mappings.idx2item[idx]
                prod = self.product_lookup[pid]
                cmp_summary = get_platform_comparison(
                    pid,
                    str(prod["title"]),
                    float(prod["price"]),
                    str(prod.get("brand", "")),
                    str(prod.get("category", "")),
                    str(prod.get("source_platform", "")),
                    str(prod.get("direct_url", "")),
                )
                out.append(
                    {
                        **prod,
                        "best_platform": cmp_summary["best_platform"],
                        "best_price": cmp_summary["best_price"],
                        "max_price_gap": cmp_summary["max_price_gap"],
                        "original_url": cmp_summary["best_url"],
                        "score": round(float(sc), 4),
                        "match_pct": int(np.clip(round(65 + 34 * float(sc)), 65, 99)),
                        "reason": badge,
                        "reason_type": "similar",
                    }
                )
                if len(out) >= k:
                    break
            return out

        return {
            "similar": hydrate(sim_pairs, "Visually & textually similar"),
            "also_bought": hydrate(bought_pairs, "Customers also bought"),
        }
