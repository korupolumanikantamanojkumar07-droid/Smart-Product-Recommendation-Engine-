"""Shared sparse matrix structures, ID mappings, and base recommender interface."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
import numpy as np
import pandas as pd
from scipy import sparse


@dataclass
class IndexMappings:
    """Bidirectional mappings between external IDs and contiguous matrix indices."""

    user2idx: dict[str, int]
    idx2user: list[str]
    item2idx: dict[str, int]
    idx2item: list[str]
    user_item_csr: sparse.csr_matrix
    item_meta_df: pd.DataFrame

    @property
    def n_users(self) -> int:
        return len(self.idx2user)

    @property
    def n_items(self) -> int:
        return len(self.idx2item)


def build_mappings(
    train_df: pd.DataFrame,
    products_df: pd.DataFrame,
) -> IndexMappings:
    """Build sparse user-item CSR interaction matrix aligned with full product catalog."""
    # Include all catalog items (so cold-start items still occupy item indices for content/hybrid)
    catalog_items = products_df["product_id"].astype(str).tolist()
    item2idx = {pid: idx for idx, pid in enumerate(catalog_items)}

    users = sorted(train_df["user_id"].astype(str).unique().tolist())
    user2idx = {uid: idx for idx, uid in enumerate(users)}

    valid_train = train_df[
        train_df["user_id"].astype(str).isin(user2idx)
        & train_df["product_id"].astype(str).isin(item2idx)
    ]
    rows = valid_train["user_id"].astype(str).map(user2idx).to_numpy(dtype=np.int32)
    cols = valid_train["product_id"].astype(str).map(item2idx).to_numpy(dtype=np.int32)
    vals = valid_train["implicit_weight"].to_numpy(dtype=np.float32)

    mat = sparse.csr_matrix(
        (vals, (rows, cols)),
        shape=(len(users), len(catalog_items)),
        dtype=np.float32,
    )
    mat.sum_duplicates()

    aligned_products = products_df.set_index("product_id").loc[catalog_items].reset_index()
    return IndexMappings(
        user2idx=user2idx,
        idx2user=users,
        item2idx=item2idx,
        idx2item=catalog_items,
        user_item_csr=mat,
        item_meta_df=aligned_products,
    )


def normalize_scores(scores: np.ndarray) -> np.ndarray:
    """Min-max normalize a 1D score vector safely to [0, 1]."""
    if scores.size == 0:
        return scores
    s_min = float(np.min(scores))
    s_max = float(np.max(scores))
    if s_max - s_min < 1e-9:
        return np.zeros_like(scores, dtype=np.float32)
    return ((scores - s_min) / (s_max - s_min)).astype(np.float32)


class RecommenderProtocol(Protocol):
    name: str

    def score_all_items(
        self,
        user_id: str,
        live_history: dict[str, float] | None = None,
    ) -> np.ndarray:
        ...
