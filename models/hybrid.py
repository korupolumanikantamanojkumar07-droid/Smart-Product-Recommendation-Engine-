"""Hybrid recommender combining ALS, Item-KNN, Content-Based, and Popularity."""

from __future__ import annotations

import numpy as np

from models.als_model import ALSRecommender
from models.base import IndexMappings, normalize_scores
from models.collaborative import ItemKNNRecommender
from models.content_based import ContentBasedRecommender
from models.popularity import PopularityRecommender


class HybridRecommender:
    """Tunable weighted ensemble with adaptive cold-start weighting and explanations."""

    name = "hybrid"

    def __init__(
        self,
        popularity: PopularityRecommender,
        content: ContentBasedRecommender,
        item_knn: ItemKNNRecommender,
        als: ALSRecommender,
        mappings: IndexMappings,
        alpha_als: float = 0.45,
        alpha_item_knn: float = 0.20,
        alpha_content: float = 0.25,
        alpha_popularity: float = 0.10,
    ):
        self.popularity = popularity
        self.content = content
        self.item_knn = item_knn
        self.als = als
        self.mappings = mappings
        self.alpha_als = alpha_als
        self.alpha_item_knn = alpha_item_knn
        self.alpha_content = alpha_content
        self.alpha_popularity = alpha_popularity

    def score_components(
        self,
        user_id: str,
        live_history: dict[str, float] | None = None,
    ) -> dict[str, np.ndarray]:
        pop_s = self.popularity.score_all_items(user_id, live_history)
        cnt_s = self.content.score_all_items(user_id, live_history)
        knn_s = self.item_knn.score_all_items(user_id, live_history)
        als_s = self.als.score_all_items(user_id, live_history)

        has_als = float(np.max(als_s)) > 0 if als_s.size else False
        has_cnt = float(np.max(cnt_s)) > 0 if cnt_s.size else False
        has_knn = float(np.max(knn_s)) > 0 if knn_s.size else False

        if not has_als and not has_cnt and not has_knn:
            # Pure cold start: rely on popularity
            total = pop_s
        elif not has_als:
            # Live session user with 1-2 clicks/views not yet in training matrix
            total = normalize_scores(0.50 * cnt_s + 0.30 * knn_s + 0.20 * pop_s)
        else:
            total = normalize_scores(
                self.alpha_als * als_s
                + self.alpha_item_knn * knn_s
                + self.alpha_content * cnt_s
                + self.alpha_popularity * pop_s
            )

        return {
            "total": total,
            "als": als_s,
            "item_knn": knn_s,
            "content": cnt_s,
            "popularity": pop_s,
        }

    def score_all_items(
        self,
        user_id: str,
        live_history: dict[str, float] | None = None,
    ) -> np.ndarray:
        return self.score_components(user_id, live_history)["total"]
