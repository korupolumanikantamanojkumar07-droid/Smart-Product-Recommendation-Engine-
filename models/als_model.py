"""Implicit ALS Matrix Factorization recommender with FAISS item-factor index."""

from __future__ import annotations

import faiss
from implicit.als import AlternatingLeastSquares
import numpy as np
from scipy import sparse
from threadpoolctl import threadpool_limits

from models.base import IndexMappings, normalize_scores


class ALSRecommender:
    """Fast Matrix Factorization using `implicit` ALS and FAISS nearest-neighbor search."""

    name = "als"

    def __init__(
        self,
        factors: int = 64,
        regularization: float = 0.05,
        iterations: int = 20,
        alpha: float = 15.0,
        random_state: int = 42,
    ):
        self.factors = factors
        self.regularization = regularization
        self.iterations = iterations
        self.alpha = alpha
        self.random_state = random_state

        self.user_factors: np.ndarray = np.empty((0, 0), dtype=np.float32)
        self.item_factors: np.ndarray = np.empty((0, 0), dtype=np.float32)
        self.item_faiss_index: faiss.IndexFlatIP | None = None
        self.YtY: np.ndarray = np.empty((0, 0), dtype=np.float32)
        self.mappings: IndexMappings | None = None

    def fit(self, mappings: IndexMappings) -> "ALSRecommender":
        self.mappings = mappings
        # implicit expects confidence matrix C_ui = 1 + alpha * r_ui (passed as alpha * R)
        conf = (mappings.user_item_csr * float(self.alpha)).astype(np.float32)

        model = AlternatingLeastSquares(
            factors=self.factors,
            regularization=self.regularization,
            iterations=self.iterations,
            random_state=self.random_state,
            use_gpu=False,
        )
        with threadpool_limits(limits=1, user_api="blas"):
            model.fit(conf, show_progress=False)

        self.user_factors = np.ascontiguousarray(model.user_factors, dtype=np.float32)
        self.item_factors = np.ascontiguousarray(model.item_factors, dtype=np.float32)
        self.YtY = (self.item_factors.T @ self.item_factors).astype(np.float32)

        # Build L2-normalized FAISS IndexFlatIP over item embeddings
        norms = np.linalg.norm(self.item_factors, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        norm_items = np.ascontiguousarray(self.item_factors / norms, dtype=np.float32)
        self.item_faiss_index = faiss.IndexFlatIP(norm_items.shape[1])
        self.item_faiss_index.add(norm_items)
        return self

    def _fold_in_user(self, item_indices: np.ndarray, weights: np.ndarray) -> np.ndarray:
        """Closed-form ALS user factor update for a live or folded-in user."""
        if len(item_indices) == 0:
            return np.zeros(self.factors, dtype=np.float32)
        Y_u = self.item_factors[item_indices]
        c_u = 1.0 + self.alpha * np.maximum(0.0, weights)
        # (Y^T Y + Y_u^T (C_u - I) Y_u + reg * I) x = Y_u^T C_u p_u
        A = self.YtY + (Y_u.T * (c_u - 1.0)) @ Y_u + self.regularization * np.eye(self.factors, dtype=np.float32)
        b = Y_u.T @ c_u
        return np.linalg.solve(A, b).astype(np.float32)

    def similar_items(self, item_idx: int, k: int = 10) -> list[tuple[int, float]]:
        if self.item_faiss_index is None or item_idx < 0 or item_idx >= len(self.item_factors):
            return []
        vec = self.item_factors[item_idx : item_idx + 1]
        norm = float(np.linalg.norm(vec))
        if norm == 0:
            return []
        q = np.ascontiguousarray(vec / norm, dtype=np.float32)
        scores, idxs = self.item_faiss_index.search(q, min(k + 1, len(self.item_factors)))
        return [
            (int(i), float(max(0.0, s)))
            for i, s in zip(idxs[0], scores[0])
            if i >= 0 and i != item_idx
        ][:k]

    def score_all_items(
        self,
        user_id: str,
        live_history: dict[str, float] | None = None,
    ) -> np.ndarray:
        if self.mappings is None or self.item_factors.size == 0:
            return np.zeros(0, dtype=np.float32)

        n_items = self.mappings.n_items
        uidx = self.mappings.user2idx.get(user_id)

        if live_history:
            # Merge historical train interactions with live session actions via fast fold-in
            merged: dict[int, float] = {}
            if uidx is not None:
                row = self.mappings.user_item_csr[uidx]
                for i, v in zip(row.indices, row.data):
                    merged[int(i)] = float(v)
            for pid, w in live_history.items():
                iidx = self.mappings.item2idx.get(pid)
                if iidx is not None:
                    merged[iidx] = max(0.0, merged.get(iidx, 0.0) + float(w))
            if not merged:
                return np.zeros(n_items, dtype=np.float32)
            idxs = np.array(list(merged.keys()), dtype=np.int32)
            vals = np.array(list(merged.values()), dtype=np.float32)
            u_vec = self._fold_in_user(idxs, vals)
        elif uidx is not None:
            u_vec = self.user_factors[uidx]
        else:
            return np.zeros(n_items, dtype=np.float32)

        raw = self.item_factors @ u_vec
        return normalize_scores(np.clip(raw, 0.0, None))
