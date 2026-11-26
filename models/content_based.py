"""Content-based filtering using TF-IDF + category/brand/price features + FAISS."""

from __future__ import annotations

import faiss
import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import OneHotEncoder, StandardScaler, normalize

from models.base import IndexMappings, normalize_scores


class ContentBasedRecommender:
    """Combines TF-IDF text vectors with structured metadata and FAISS cosine lookup."""

    name = "content"

    def __init__(
        self,
        max_tfidf_features: int = 5000,
        ngram_range: tuple[int, int] = (1, 2),
        text_weight: float = 0.70,
        category_weight: float = 0.15,
        brand_weight: float = 0.10,
        price_weight: float = 0.05,
        top_k_neighbors: int = 50,
        embed_dim: int = 128,
    ):
        self.max_tfidf_features = max_tfidf_features
        self.ngram_range = tuple(ngram_range)
        self.text_weight = text_weight
        self.category_weight = category_weight
        self.brand_weight = brand_weight
        self.price_weight = price_weight
        self.top_k_neighbors = top_k_neighbors
        self.embed_dim = embed_dim

        self.item_embeddings: np.ndarray = np.empty((0, 0), dtype=np.float32)
        self.faiss_index: faiss.IndexFlatIP | None = None
        self.sim_neighbors_idx: np.ndarray = np.empty((0, 0), dtype=np.int32)
        self.sim_neighbors_score: np.ndarray = np.empty((0, 0), dtype=np.float32)
        self.mappings: IndexMappings | None = None

    def fit(self, mappings: IndexMappings) -> "ContentBasedRecommender":
        self.mappings = mappings
        meta = mappings.item_meta_df

        corpus = (meta["title"].fillna("") + " " + meta["description"].fillna("")).tolist()
        tfidf = TfidfVectorizer(
            max_features=self.max_tfidf_features,
            ngram_range=self.ngram_range,
            stop_words="english",
            sublinear_tf=True,
            dtype=np.float32,
        )
        text_mat = normalize(tfidf.fit_transform(corpus))

        cat_enc = OneHotEncoder(handle_unknown="ignore", dtype=np.float32)
        cat_mat = normalize(cat_enc.fit_transform(meta[["category"]].fillna("Personal Care")))

        # Limit rare brands to avoid excessive sparsity
        top_brands = set(meta["brand"].value_counts().head(450).index)
        brands = meta["brand"].where(meta["brand"].isin(top_brands), "Other")
        brand_enc = OneHotEncoder(handle_unknown="ignore", dtype=np.float32)
        brand_mat = normalize(brand_enc.fit_transform(brands.to_frame()))

        scaler = StandardScaler()
        num_feats = np.column_stack([
            np.log1p(meta["price"].to_numpy(dtype=np.float32)),
            meta["average_rating"].to_numpy(dtype=np.float32),
        ])
        num_mat = sparse.csr_matrix(normalize(scaler.fit_transform(num_feats)).astype(np.float32))

        combined = sparse.hstack(
            [
                text_mat * self.text_weight,
                cat_mat * self.category_weight,
                brand_mat * self.brand_weight,
                num_mat * self.price_weight,
            ],
            format="csr",
        )
        combined = normalize(combined).astype(np.float32)

        # Project to dense L2-normalized embeddings for ultra-fast FAISS cosine search
        target_dim = min(self.embed_dim, max(2, combined.shape[1] - 1), max(2, combined.shape[0] - 1))
        svd = TruncatedSVD(n_components=target_dim, random_state=42)
        dense_emb = svd.fit_transform(combined).astype(np.float32)
        norms = np.linalg.norm(dense_emb, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        self.item_embeddings = np.ascontiguousarray(dense_emb / norms, dtype=np.float32)

        self.faiss_index = faiss.IndexFlatIP(self.item_embeddings.shape[1])
        self.faiss_index.add(self.item_embeddings)

        # Precompute top-K neighbors via FAISS in milliseconds
        k = min(self.top_k_neighbors + 1, mappings.n_items)
        scores, idxs = self.faiss_index.search(self.item_embeddings, k)
        # Drop self-match column if present
        self.sim_neighbors_idx = idxs[:, 1:].astype(np.int32)
        self.sim_neighbors_score = np.clip(scores[:, 1:], 0.0, 1.0).astype(np.float32)
        return self

    def similar_items(self, item_idx: int, k: int = 10) -> list[tuple[int, float]]:
        if self.faiss_index is None or item_idx < 0 or item_idx >= len(self.item_embeddings):
            return []
        if k <= self.sim_neighbors_idx.shape[1]:
            idxs = self.sim_neighbors_idx[item_idx, :k]
            scores = self.sim_neighbors_score[item_idx, :k]
            return [(int(i), float(s)) for i, s in zip(idxs, scores) if i >= 0 and i != item_idx]
        q = self.item_embeddings[item_idx : item_idx + 1]
        scores, idxs = self.faiss_index.search(q, min(k + 1, len(self.item_embeddings)))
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
        if self.mappings is None or self.item_embeddings.size == 0:
            return np.zeros(0, dtype=np.float32)

        n_items = self.mappings.n_items
        # Build weighted user content profile from train CSR + live history
        profile = np.zeros(self.item_embeddings.shape[1], dtype=np.float32)
        has_signal = False

        if user_id in self.mappings.user2idx:
            uidx = self.mappings.user2idx[user_id]
            row = self.mappings.user_item_csr[uidx]
            if row.nnz > 0:
                profile += row.data @ self.item_embeddings[row.indices]
                has_signal = True

        if live_history:
            for pid, w in live_history.items():
                iidx = self.mappings.item2idx.get(pid)
                if iidx is not None and w > 0:
                    profile += float(w) * self.item_embeddings[iidx]
                    has_signal = True

        if not has_signal:
            return np.zeros(n_items, dtype=np.float32)

        norm = float(np.linalg.norm(profile))
        if norm > 0:
            profile /= norm

        raw_scores = self.item_embeddings @ profile
        return normalize_scores(np.clip(raw_scores, 0.0, None))
