# Model Evaluation & Benchmark Report

Evaluated on chronological per-user train/test split (no future data leakage) at **K=10**.


## 1. Model Comparison Table

| model | precision@10 | recall@10 | map@10 | ndcg@10 | hit_rate@10 | coverage@10 | diversity@10 | novelty@10 | eval_users |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| popularity | 0.0026 | 0.02191 | 0.00629 | 0.01037 | 0.026 | 0.00093 | 0.83199 | 9.3894 | 1500 |
| content | 0.00253 | 0.02145 | 0.0081 | 0.01139 | 0.024 | 0.29001 | 0.2103 | 13.6011 | 1500 |
| user_knn | 0.00613 | 0.0532 | 0.02498 | 0.03229 | 0.05867 | 0.26913 | 0.60686 | 11.4958 | 1500 |
| item_knn | 0.00947 | 0.08353 | 0.03427 | 0.0469 | 0.09267 | 0.2229 | 0.51509 | 11.287 | 1500 |
| als | 0.00933 | 0.08158 | 0.03553 | 0.04761 | 0.09267 | 0.12863 | 0.54682 | 10.8411 | 1500 |
| ncf | 0.0022 | 0.01836 | 0.00601 | 0.00928 | 0.022 | 0.13437 | 0.69114 | 10.7713 | 1500 |
| hybrid | 0.01047 | 0.0921 | 0.0382 | 0.05215 | 0.10267 | 0.17159 | 0.42497 | 10.958 | 1500 |


## 2. Hyperparameter Tuning Summary

| param_group | model | ndcg@10 | hit_rate@10 | coverage@10 | diversity@10 |
| --- | --- | --- | --- | --- | --- |
| als_tuning | ALS(f=32,reg=0.01) | 0.03278 | 0.0775 | 0.05057 | 0.52569 |
| als_tuning | ALS(f=32,reg=0.05) | 0.03388 | 0.0825 | 0.0507 | 0.52714 |
| als_tuning | ALS(f=64,reg=0.01) | 0.04113 | 0.0975 | 0.07079 | 0.53359 |
| als_tuning | ALS(f=64,reg=0.05) | 0.04158 | 0.095 | 0.07065 | 0.53718 |
| als_tuning | ALS(f=96,reg=0.01) | 0.0439 | 0.09 | 0.08193 | 0.54676 |
| als_tuning | ALS(f=96,reg=0.05) | 0.04207 | 0.085 | 0.0842 | 0.54799 |
| hybrid_tuning | Hybrid(0.55/0.2/0.15/0.1) | 0.0607 | 0.1225 | 0.08206 | 0.48171 |
| hybrid_tuning | Hybrid(0.45/0.2/0.25/0.1) | 0.06557 | 0.135 | 0.0868 | 0.44891 |
| hybrid_tuning | Hybrid(0.35/0.25/0.3/0.1) | 0.06195 | 0.1225 | 0.092 | 0.43122 |
| hybrid_tuning | Hybrid(0.3/0.15/0.45/0.1) | 0.05942 | 0.1125 | 0.10094 | 0.35938 |


## 3. Cold-Start Analysis

- **New-User Cold Start (50 held-out users, zero history)**: Hybrid automatically routes to time-decayed Popularity fallback (`HitRate@10=0.13333`, `NDCG@10=0.03049`). Once the user views or clicks even 1 item in the live storefront, the adaptive Hybrid shifts weight to Content-Based (50%) + Item-KNN (30%) + Popularity (20%).

- **New-Item Cold Start (50 held-out items, zero training interactions)**: Content-Based TF-IDF + category/brand/price FAISS index successfully indexed and matched **100.0%** of new items immediately without retraining.


## 4. Written Analysis: Winning Model & Limitations

- **Winning Model**: **HYBRID** achieved the highest overall ranking quality (`NDCG@10=0.05215`, `HitRate@10=0.10267`), balancing collaborative personalization (ALS + Item-KNN) with content relevance and popularity prior.

- **Strengths**: Sparse matrix multiplication + FAISS cosine lookup keeps per-request inference well below 100 ms even with thousands of catalog items.

- **Limitations**: Extreme long-tail sparsity in `All_Beauty` limits pure collaborative models on 1-interaction users, and static offline splits do not capture multi-session sequential intent (which live session weighting in the serving engine mitigates).
