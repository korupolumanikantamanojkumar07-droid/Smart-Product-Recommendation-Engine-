"""Popularity-based recommender (baseline and cold-start fallback)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from models.base import IndexMappings, normalize_scores


class PopularityRecommender:
    """Time-decayed interaction popularity combined with Bayesian rating smoothing."""

    name = "popularity"

    def __init__(self, recency_halflife_days: float = 180.0, rating_weight: float = 0.25):
        self.recency_halflife_days = recency_halflife_days
        self.rating_weight = rating_weight
        self.item_scores: np.ndarray = np.array([], dtype=np.float32)
        self.category_top: dict[str, list[int]] = {}
        self.item_categories: list[str] = []

    def fit(self, train_df: pd.DataFrame, mappings: IndexMappings) -> "PopularityRecommender":
        n_items = mappings.n_items
        pop = np.zeros(n_items, dtype=np.float64)

        if not train_df.empty:
            max_ts = float(train_df["timestamp"].max())
            age_days = np.maximum(0.0, (max_ts - train_df["timestamp"].to_numpy(dtype=np.float64)) / 86400.0)
            decay = np.power(0.5, age_days / max(1.0, self.recency_halflife_days))
            weights = train_df["implicit_weight"].to_numpy(dtype=np.float64) * decay

            item_indices = train_df["product_id"].astype(str).map(mappings.item2idx).to_numpy()
            valid = ~pd.isna(item_indices)
            np.add.at(pop, item_indices[valid].astype(np.int32), weights[valid])

        pop_norm = normalize_scores(np.log1p(pop).astype(np.float32))

        meta = mappings.item_meta_df
        ratings = meta["average_rating"].to_numpy(dtype=np.float32)
        r_counts = meta["rating_number"].to_numpy(dtype=np.float32)
        global_avg = float(np.mean(ratings)) if len(ratings) else 4.0
        # Bayesian weighted rating (m = 10)
        bayes_rating = (r_counts * ratings + 10.0 * global_avg) / (r_counts + 10.0)
        rating_norm = normalize_scores(bayes_rating.astype(np.float32))

        combined = (1.0 - self.rating_weight) * pop_norm + self.rating_weight * rating_norm
        self.item_scores = normalize_scores(combined)
        self.item_categories = meta["category"].astype(str).tolist()

        # Precompute top item indices per category
        self.category_top = {}
        for idx, cat in enumerate(self.item_categories):
            self.category_top.setdefault(cat, []).append(idx)
        for cat, idxs in self.category_top.items():
            idxs.sort(key=lambda i: float(self.item_scores[i]), reverse=True)

        return self

    def score_all_items(
        self,
        user_id: str,
        live_history: dict[str, float] | None = None,
    ) -> np.ndarray:
        return self.item_scores.copy()

    def explain(self, item_idx: int) -> str:
        cat = self.item_categories[item_idx] if 0 <= item_idx < len(self.item_categories) else "Beauty"
        return f"Trending in {cat}"
