"""Ranking and beyond-accuracy recommendation metrics (Precision, Recall, MAP, NDCG,
Hit Rate, Catalog Coverage, Intra-list Diversity, and Novelty).
"""

from __future__ import annotations

import math
from typing import Iterable
import numpy as np


def precision_at_k(recommended: list[int], relevant: set[int], k: int) -> float:
    if k <= 0:
        return 0.0
    top_k = recommended[:k]
    hits = sum(1 for item in top_k if item in relevant)
    return hits / float(k)


def recall_at_k(recommended: list[int], relevant: set[int], k: int) -> float:
    if not relevant:
        return 0.0
    top_k = recommended[:k]
    hits = sum(1 for item in top_k if item in relevant)
    return hits / float(len(relevant))


def average_precision_at_k(recommended: list[int], relevant: set[int], k: int) -> float:
    if not relevant:
        return 0.0
    top_k = recommended[:k]
    hits = 0
    sum_prec = 0.0
    for idx, item in enumerate(top_k, start=1):
        if item in relevant:
            hits += 1
            sum_prec += hits / float(idx)
    return sum_prec / float(min(len(relevant), k))


def ndcg_at_k(recommended: list[int], relevant: set[int], k: int) -> float:
    if not relevant:
        return 0.0
    top_k = recommended[:k]
    dcg = 0.0
    for idx, item in enumerate(top_k, start=1):
        if item in relevant:
            dcg += 1.0 / math.log2(idx + 1)
    ideal_hits = min(len(relevant), k)
    idcg = sum(1.0 / math.log2(idx + 1) for idx in range(1, ideal_hits + 1))
    return dcg / idcg if idcg > 0 else 0.0


def hit_rate_at_k(recommended: list[int], relevant: set[int], k: int) -> float:
    return 1.0 if any(item in relevant for item in recommended[:k]) else 0.0


def catalog_coverage(all_recommended: Iterable[list[int]], total_items: int, k: int) -> float:
    if total_items <= 0:
        return 0.0
    unique_items: set[int] = set()
    for recs in all_recommended:
        unique_items.update(recs[:k])
    return len(unique_items) / float(total_items)


def intra_list_diversity(
    recommended: list[int],
    item_embeddings: np.ndarray,
    k: int,
) -> float:
    """1 - average pairwise cosine similarity among top-K recommended items."""
    top_k = [i for i in recommended[:k] if 0 <= i < len(item_embeddings)]
    if len(top_k) < 2:
        return 0.0
    vecs = item_embeddings[top_k]
    sim_mat = vecs @ vecs.T
    n = len(top_k)
    upper_sum = (float(np.sum(sim_mat)) - float(np.trace(sim_mat))) / 2.0
    pairs = n * (n - 1) / 2.0
    avg_sim = upper_sum / pairs
    return float(np.clip(1.0 - avg_sim, 0.0, 1.0))


def novelty_at_k(
    recommended: list[int],
    item_probs: np.ndarray,
    k: int,
) -> float:
    """Mean self-information -log2(p(item)) across top-K items."""
    top_k = [i for i in recommended[:k] if 0 <= i < len(item_probs)]
    if not top_k:
        return 0.0
    probs = np.clip(item_probs[top_k], 1e-9, 1.0)
    return float(np.mean(-np.log2(probs)))
