"""Unit tests for ranking/beyond-accuracy metrics and sparse recommender models."""

from __future__ import annotations

import numpy as np
import pandas as pd

from evaluation.metrics import (
    average_precision_at_k,
    catalog_coverage,
    hit_rate_at_k,
    intra_list_diversity,
    ndcg_at_k,
    novelty_at_k,
    precision_at_k,
    recall_at_k,
)
from models.als_model import ALSRecommender
from models.base import build_mappings
from models.collaborative import ItemKNNRecommender, UserKNNRecommender
from models.content_based import ContentBasedRecommender
from models.hybrid import HybridRecommender
from models.popularity import PopularityRecommender


def _toy_data():
    products = pd.DataFrame(
        [
            {"product_id": "P1", "title": "Hydrating Vitamin C Serum", "brand": "Glow", "category": "Skin Care", "category_icon": "droplets", "price": 24.0, "price_imputed": False, "description": "Brightening facial serum", "image_url": "", "average_rating": 4.8, "rating_number": 120, "in_stock": True},
            {"product_id": "P2", "title": "Hyaluronic Acid Moisturizer", "brand": "Glow", "category": "Skin Care", "category_icon": "droplets", "price": 22.0, "price_imputed": False, "description": "Deep hydration face cream", "image_url": "", "average_rating": 4.6, "rating_number": 80, "in_stock": True},
            {"product_id": "P3", "title": "Argan Oil Repair Shampoo", "brand": "Silk", "category": "Hair Care", "category_icon": "sparkles", "price": 18.0, "price_imputed": False, "description": "Nourishing hair shampoo", "image_url": "", "average_rating": 4.4, "rating_number": 60, "in_stock": True},
            {"product_id": "P4", "title": "Keratin Hair Mask", "brand": "Silk", "category": "Hair Care", "category_icon": "sparkles", "price": 28.0, "price_imputed": False, "description": "Deep conditioning hair mask", "image_url": "", "average_rating": 4.7, "rating_number": 45, "in_stock": True},
            {"product_id": "P5", "title": "Matte Velvet Lipstick", "brand": "Luxe", "category": "Makeup", "category_icon": "palette", "price": 16.0, "price_imputed": False, "description": "Longwear matte lip color", "image_url": "", "average_rating": 4.2, "rating_number": 30, "in_stock": False},
        ]
    )
    train = pd.DataFrame(
        [
            {"user_id": "U1", "product_id": "P1", "rating": 5.0, "timestamp": 1000, "implicit_weight": 5.5},
            {"user_id": "U1", "product_id": "P2", "rating": 4.0, "timestamp": 1100, "implicit_weight": 4.5},
            {"user_id": "U2", "product_id": "P1", "rating": 5.0, "timestamp": 1000, "implicit_weight": 5.5},
            {"user_id": "U2", "product_id": "P3", "rating": 4.0, "timestamp": 1200, "implicit_weight": 4.0},
            {"user_id": "U3", "product_id": "P3", "rating": 5.0, "timestamp": 1300, "implicit_weight": 5.5},
            {"user_id": "U3", "product_id": "P4", "rating": 5.0, "timestamp": 1400, "implicit_weight": 5.5},
        ]
    )
    return train, products


def test_metrics_exact_values() -> None:
    recs = [0, 1, 2, 3]
    rel = {1, 3}
    assert precision_at_k(recs, rel, 2) == 0.5
    assert recall_at_k(recs, rel, 2) == 0.5
    assert hit_rate_at_k(recs, rel, 2) == 1.0
    assert 0.0 < average_precision_at_k(recs, rel, 4) <= 1.0
    assert 0.0 < ndcg_at_k(recs, rel, 4) <= 1.0
    assert catalog_coverage([recs], 10, 4) == 0.4

    emb = np.eye(4, dtype=np.float32)
    assert intra_list_diversity(recs, emb, 4) == 1.0
    probs = np.array([0.25, 0.25, 0.25, 0.25], dtype=np.float32)
    assert np.isclose(novelty_at_k(recs, probs, 4), 2.0)


def test_all_models_score_and_cold_start() -> None:
    train, products = _toy_data()
    mappings = build_mappings(train, products)
    assert mappings.user_item_csr.shape == (3, 5)

    pop = PopularityRecommender().fit(train, mappings)
    cnt = ContentBasedRecommender(max_tfidf_features=100, embed_dim=4).fit(mappings)
    iknn = ItemKNNRecommender(k=3, shrinkage=1.0).fit(mappings)
    uknn = UserKNNRecommender(k=3, shrinkage=1.0).fit(mappings)
    als = ALSRecommender(factors=4, iterations=5).fit(mappings)
    hyb = HybridRecommender(pop, cnt, iknn, als, mappings)

    for model in (pop, cnt, iknn, uknn, als, hyb):
        warm_scores = model.score_all_items("U1")
        assert warm_scores.shape == (5,)
        cold_scores = model.score_all_items("UNKNOWN_COLD_USER")
        assert cold_scores.shape == (5,)

    # Cold-start user with live click on Hair Care item P3 should boost Hair Care item P4 in content/hybrid
    live_hyb = hyb.score_all_items("UNKNOWN_COLD_USER", live_history={"P3": 3.0})
    assert live_hyb[3] > 0  # P4
