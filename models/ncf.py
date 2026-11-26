"""Bonus Neural Collaborative Filtering (NeuMF: GMF + MLP embeddings) in PyTorch."""

from __future__ import annotations

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

from models.base import IndexMappings, normalize_scores


class _NeuMFNet(nn.Module):
    """GMF + MLP fusion network for implicit feedback recommendation."""

    def __init__(self, n_users: int, n_items: int, emb_dim: int = 32, hidden_dims: tuple[int, ...] = (64, 32)):
        super().__init__()
        self.gmf_user = nn.Embedding(n_users, emb_dim)
        self.gmf_item = nn.Embedding(n_items, emb_dim)
        self.mlp_user = nn.Embedding(n_users, emb_dim)
        self.mlp_item = nn.Embedding(n_items, emb_dim)

        layers: list[nn.Module] = []
        in_dim = emb_dim * 2
        for h in hidden_dims:
            layers.append(nn.Linear(in_dim, h))
            layers.append(nn.ReLU())
            layers.append(nn.Dropout(0.15))
            in_dim = h
        self.mlp = nn.Sequential(*layers)
        self.head = nn.Linear(emb_dim + in_dim, 1)

        for emb in (self.gmf_user, self.gmf_item, self.mlp_user, self.mlp_item):
            nn.init.normal_(emb.weight, std=0.05)

    def forward(self, users: torch.Tensor, items: torch.Tensor) -> torch.Tensor:
        gmf = self.gmf_user(users) * self.gmf_item(items)
        mlp_in = torch.cat([self.mlp_user(users), self.mlp_item(items)], dim=-1)
        mlp_out = self.mlp(mlp_in)
        return self.head(torch.cat([gmf, mlp_out], dim=-1)).squeeze(-1)


class NCFRecommender:
    """Neural Collaborative Filtering wrapper supporting fast CPU scoring."""

    name = "ncf"

    def __init__(
        self,
        embedding_dim: int = 32,
        hidden_dims: list[int] | tuple[int, ...] = (64, 32),
        learning_rate: float = 0.002,
        batch_size: int = 1024,
        epochs: int = 8,
        neg_samples: int = 4,
    ):
        self.embedding_dim = embedding_dim
        self.hidden_dims = tuple(hidden_dims)
        self.learning_rate = learning_rate
        self.batch_size = batch_size
        self.epochs = epochs
        self.neg_samples = neg_samples

        self.net: _NeuMFNet | None = None
        self.mappings: IndexMappings | None = None
        self.item_indices_tensor: torch.Tensor | None = None

    def fit(self, mappings: IndexMappings) -> "NCFRecommender":
        self.mappings = mappings
        torch.manual_seed(42)
        rng = np.random.default_rng(42)

        R = mappings.user_item_csr.tocoo()
        pos_u = R.row.astype(np.int64)
        pos_i = R.col.astype(np.int64)
        n_pos = len(pos_u)

        if n_pos == 0 or mappings.n_users == 0 or mappings.n_items == 0:
            return self

        # Vectorized negative sampling
        neg_u = np.repeat(pos_u, self.neg_samples)
        neg_i = rng.integers(0, mappings.n_items, size=n_pos * self.neg_samples, dtype=np.int64)

        all_u = np.concatenate([pos_u, neg_u])
        all_i = np.concatenate([pos_i, neg_i])
        all_y = np.concatenate([
            np.ones(n_pos, dtype=np.float32),
            np.zeros(len(neg_u), dtype=np.float32),
        ])

        ds = TensorDataset(torch.from_numpy(all_u), torch.from_numpy(all_i), torch.from_numpy(all_y))
        loader = DataLoader(ds, batch_size=self.batch_size, shuffle=True)

        self.net = _NeuMFNet(mappings.n_users, mappings.n_items, self.embedding_dim, self.hidden_dims)
        opt = torch.optim.AdamW(self.net.parameters(), lr=self.learning_rate, weight_decay=1e-4)
        loss_fn = nn.BCEWithLogitsLoss()

        self.net.train()
        for _ in range(self.epochs):
            for bu, bi, by in loader:
                opt.zero_grad()
                logits = self.net(bu, bi)
                loss = loss_fn(logits, by)
                loss.backward()
                opt.step()

        self.net.eval()
        self.item_indices_tensor = torch.arange(mappings.n_items, dtype=torch.long)
        return self

    def score_all_items(
        self,
        user_id: str,
        live_history: dict[str, float] | None = None,
    ) -> np.ndarray:
        if self.mappings is None or self.net is None or self.item_indices_tensor is None:
            return np.zeros(0, dtype=np.float32)

        uidx = self.mappings.user2idx.get(user_id)
        if uidx is None:
            # Cold-start / unseen user: NCF has no user embedding; return zeros for hybrid/pop fallback
            return np.zeros(self.mappings.n_items, dtype=np.float32)

        with torch.no_grad():
            u_tensor = torch.full((self.mappings.n_items,), uidx, dtype=torch.long)
            logits = self.net(u_tensor, self.item_indices_tensor)
            probs = torch.sigmoid(logits).cpu().numpy().astype(np.float32)
        return normalize_scores(probs)
