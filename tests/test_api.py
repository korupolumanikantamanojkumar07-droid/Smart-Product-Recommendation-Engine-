"""Integration tests for FastAPI endpoints, cold-start handling, and Excel export."""

from __future__ import annotations

from fastapi.testclient import TestClient

from api.main import app


def test_api_end_to_end_and_edge_cases() -> None:
    with TestClient(app) as client:
        r_health = client.get("/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"

        # Cold-start unknown user recommendation (<100ms target once warmed)
        r_rec = client.get("/recommend?user_id=COLD_USER_XYZ&k=5&model=hybrid")
        assert r_rec.status_code == 200
        body = r_rec.json()
        assert body["is_cold_start"] is True
        assert len(body["items"]) == 5
        assert all(item["in_stock"] is True for item in body["items"])

        first_pid = body["items"][0]["product_id"]

        # Category-accurate marketplace availability & refresh rotation
        r_sim = client.get(f"/similar/{first_pid}?k=4")
        assert r_sim.status_code == 200
        sim_body = r_sim.json()
        assert sim_body["product"]["product_id"] == first_pid
        offers = sim_body["platform_comparison"]["offers"]
        assert len(offers) >= 2
        assert sim_body["platform_comparison"]["currency"] == "INR"
        amazon_offer = next(o for o in offers if o["platform_id"] == "amazon")
        assert amazon_offer["url"].startswith("https://www.amazon.in/s?k=")
        assert sim_body["platform_comparison"]["original_amazon_asin_url"].startswith("https://www.amazon.com/dp/")

        # Electronics must NOT include Myntra or AJIO
        r_elec = client.get("/products?category=Electronics&page_size=1")
        elec_pid = r_elec.json()["items"][0]["product_id"]
        elec_offers = client.get(f"/similar/{elec_pid}").json()["platform_comparison"]["offers"]
        assert {o["platform_id"] for o in elec_offers} == {"amazon", "flipkart"}

        # Refresh rotation returns new products when excluding previous IDs
        r_rec2 = client.get(
            f"/recommend?user_id=COLD_USER_XYZ&k=5&model=hybrid&refresh_seed=999&exclude_ids={first_pid}"
        )
        assert r_rec2.status_code == 200
        assert first_pid not in {it["product_id"] for it in r_rec2.json()["items"]}

        # Multi-token strict search + brand prioritization + brand_q across all brands
        r_search = client.get("/products?q=sony&sort=relevance")
        assert r_search.status_code == 200
        s_body = r_search.json()
        assert s_body["total"] >= 10
        assert "sony" in s_body["items"][0]["brand"].lower()

        r_bq = client.get("/products?brand_q=anker")
        assert r_bq.status_code == 200
        assert any("anker" in b["brand"].lower() for b in r_bq.json()["facets"]["brands"])

        r_ac = client.get("/autocomplete?q=samsung")
        assert r_ac.status_code == 200
        assert len(r_ac.json()["brand_matches"]) >= 1

        # Cart app-comparison & product links export
        r_cmp = client.post("/cart/compare", json={"items": [{"product_id": elec_pid, "quantity": 2, "price": 500}]})
        assert r_cmp.status_code == 200
        assert {p["platform_id"] for p in r_cmp.json()["platforms"]} == {"amazon", "flipkart"}

        r_links = client.get("/export/product-links")
        assert r_links.status_code == 200
        assert r_links.json()["count"] > 1000

        # Continue with Google local storage verification
        r_google = client.post(
            "/auth/google",
            json={"name": "Aarav Test", "email": "aarav.test@gmail.com", "google_sub": "sub_123"},
        )
        assert r_google.status_code == 200
        assert r_google.json()["auth_provider"] == "google"
        r_users = client.get("/auth/users")
        assert r_users.status_code == 200
        assert any(u["email"] == "aarav.test@gmail.com" for u in r_users.json()["users"])

        # Unknown product 404
        assert client.get("/similar/NONEXISTENT_ASIN").status_code == 404

        # Live interaction logging
        r_int = client.post(
            "/interaction",
            json={
                "user_id": "COLD_USER_XYZ",
                "product_id": first_pid,
                "event_type": "add-to-cart",
                "from_recommendation": True,
                "model_used": "hybrid",
            },
        )
        assert r_int.status_code == 200
        assert r_int.json()["status"] == "logged"

        # Metrics & Excel export
        assert client.get("/metrics").status_code == 200
        r_xlsx = client.get("/export/excel")
        assert r_xlsx.status_code == 200
        assert "spreadsheetml" in r_xlsx.headers["content-type"]
