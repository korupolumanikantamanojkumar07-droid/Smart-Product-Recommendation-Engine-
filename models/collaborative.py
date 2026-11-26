"""Sparse User-based and Item-based Collaborative Filtering (KNN with shrinkage)."""

from __future__ import annotations

import numpy as np
from scipy import sparse
from sklearn.preprocessing import normalize

from models.base import IndexMappings, normalize_scores


def _keep_top_k_sparse(mat: sparse.csr_matrix, k: int) -> sparse.csr_matrix:
    """Retain only the top-k largest positive entries per row in a sparse CSR matrix."""
    n_rows = mat.shape[0]
    indptr = np.zeros(n_rows + 1, dtype=np.int32)
    indices_list: list[np.ndarray] = []
    data_list: list[np.ndarray] = []

    for i in range(n_rows):
        start, end = mat.indptr[i], mat.indptr[i + 1]
        row_idx = mat.indices[start:end]
        row_val = mat.data[start:end]
        # Remove self-similarity
        mask = row_idx != i
        row_idx = row_idx[mask]
        row_val = row_val[mask]
        if len(row_val) > k:
            top_pos = np.argpartition(row_val, -k)[-k:]
            top_pos = top_pos[np.argsort(row_val[top_pos])[::-1]]
            row_idx = row_idx[top_pos]
            row_val = row_val[top_pos]
        indices_list.append(row_idx.astype(np.int32))
        data_list.append(row_val.astype(np.float32))
        indptr[i + 1] = indptr[i] + len(row_idx)

    if indptr[-1] == 0:
        return sparse.csr_matrix(mat.shape, dtype=np.float32)

    return sparse.csr_matrix(
        (np.concatenate(data_list), np.concatenate(indices_list), indptr),
        shape=mat.shape,
        dtype=np.float32,
    )


class ItemKNNRecommender:
    """Sparse Item-Item Cosine KNN with co-occurrence shrinkage."""

    name = "item_knn"

    def __init__(self, k: int = 40, shrinkage: float = 10.0):
        self.k = k
        self.shrinkage = shrinkage
        self.item_sim_csr: sparse.csr_matrix | None = None
        self.mappings: IndexMappings | None = None

    def fit(self, mappings: IndexMappings) -> "ItemKNNRecommender":
        self.mappings = mappings
        R = mappings.user_item_csr.astype(np.float32)

        # Normalize columns (items) to compute sparse cosine similarity
        R_csc = R.tocsc()
        R_item_norm = normalize(R_csc, axis=0)
        sim = (R_item_norm.T @ R_item_norm).tocsr()

        # Co-occurrence counts for shrinkage: n_ij / (n_ij + shrinkage)
        R_bin = R_csc.copy()
        R_bin.data = np.ones_like(R_bin.data)
        co = (R_bin.T @ R_bin).tocsr()

        if self.shrinkage > 0 and sim.nnz > 0:
            # Element-wise shrinkage only on non-zero entries of sim
            co_matched = co.multiply(sim > 0)
            # Align data cleanly via coo or direct lookup
            sim_coo = sim.tocoo()
            co_vals = np.asarray(co[sim_coo.row, sim_coo.col]).ravel().astype(np.float32)
            shrunk_data = sim_coo.data * (co_vals / (co_vals + self.shrinkage))
            sim = sparse.csr_matrix((shrunk_data, (sim_coo.row, sim_coo.col)), shape=sim.shape, dtype=np.float32)

        self.item_sim_csr = _keep_top_k_sparse(sim, self.k)
        return self

    def similar_items(self, item_idx: int, k: int = 10) -> list[tuple[int, float]]:
        if self.item_sim_csr is None or item_idx < 0 or item_idx >= self.item_sim_csr.shape[0]:
            return []
        row = self.item_sim_csr[item_idx]
        if row.nnz == 0:
            return []
        order = np.argsort(row.data)[::-1][:k]
        return [(int(row.indices[p]), float(row.data[p])) for p in order]

    def _build_user_vector(self, user_id: str, live_history: dict[str, float] | None) -> sparse.csr_matrix:
        assert self.mappings is not None
        n_items = self.mappings.n_items
        vec = np.zeros(n_items, dtype=np.float32)
        if user_id in self.mappings.user2idx:
            row = self.mappings.user_item_csr[self.mappings.user2idx[user_id]]
            vec[row.indices] = row.data
        if live_history:
            for pid, w in live_history.items():
                iidx = self.mappings.item2idx.get(pid)
                if iidx is not None:
                    vec[iidx] = max(0.0, vec[iidx] + float(w))
        return sparse.csr_matrix(vec)

    def score_all_items(
        self,
        user_id: str,
        live_history: dict[str, float] | None = None,
    ) -> np.ndarray:
        if self.mappings is None or self.item_sim_csr is None:
            return np.zeros(0, dtype=np.float32)
        u_vec = self._build_user_vector(user_id, live_history)
        if u_vec.nnz == 0:
            return np.zeros(self.mappings.n_items, dtype=np.float32)
        scores = (u_vec @ self.item_sim_csr).toarray().ravel()
        return normalize_scores(np.clip(scores, 0.0, None))


class UserKNNRecommender:
    """Sparse User-User Cosine KNN computed on demand via normalized CSR matrix."""

    name = "user_knn"

    def __init__(self, k: int = 30, shrinkage: float = 10.0):
        self.k = k
        self.shrinkage = shrinkage
        self.R: sparse.csr_matrix | None = None
        self.R_user_norm: sparse.csr_matrix | None = None
        self.mappings: IndexMappings | None = None

    def fit(self, mappings: IndexMappings) -> "UserKNNRecommender":
        self.mappings = mappings
        self.R = mappings.user_item_csr.astype(np.float32)
        self.R_user_norm = normalize(self.R, axis=1).tocsr()
        return self

    def score_all_items(
        self,
        user_id: str,
        live_history: dict[str, float] | None = None,
    ) -> np.ndarray:
        if self.mappings is None or self.R is None or self.R_user_norm is None:
            return np.zeros(0, dtype=np.float32)

        n_items = self.mappings.n_items
        vec = np.zeros(n_items, dtype=np.float32)
        uidx = self.mappings.user2idx.get(user_id)
        if uidx is not None:
            row = self.R[uidx]
            vec[row.indices] = row.data
        if live_history:
            for pid, w in live_history.items():
                iidx = self.mappings.item2idx.get(pid)
                if iidx is not None:
                    vec[iidx] = max(0.0, vec[iidx] + float(w))

        norm = float(np.linalg.norm(vec))
        if norm < 1e-9:
            return np.zeros(n_items, dtype=np.float32)

        u_norm = sparse.csr_matrix((vec / norm).astype(np.float32))
        sims = (u_norm @ self.R_user_norm.T).toarray().ravel()
        if uidx is not None:
            sims[uidx] = 0.0

        pos_mask = sims > 0
        if not np.any(pos_mask):
            return np.zeros(n_items, dtype=np.float32)

        top_k = min(self.k, int(np.sum(pos_mask)))
        top_users = np.argpartition(sims, -top_k)[-top_k:]
        top_sims = sims[top_users]

        neighbor_mat = self.R[top_users]
        raw_scores = (top_sims @ neighbor_mat).ravel()
        return normalize_scores(np.clip(raw_scores, 0.0, None))
