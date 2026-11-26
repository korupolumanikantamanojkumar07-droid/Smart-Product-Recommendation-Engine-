"""Parallel multi-source dataset downloader (Amazon Reviews 2023 + Flipkart + Myntra)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import base64
import gzip
import json
from pathlib import Path
import shutil
import sys
import urllib.request
import zlib

from config_loader import load_config, resolve_path

MANUAL_INSTRUCTIONS = """
========================================================================
MANUAL DOWNLOAD INSTRUCTIONS (Backup)
========================================================================
Place the Amazon 2023 category .gz files and/or Flipkart/Myntra CSV files
inside:
  {raw_dir}
Then run: python -m data.preprocess
========================================================================
"""


def _verify_gzip(path: Path) -> bool:
    if not path.exists() or path.stat().st_size < 1024:
        return False
    try:
        with gzip.open(path, "rb") as gz:
            gz.read(1024)
        return True
    except Exception:
        return False


def download_plain_file(url: str, dest: Path) -> Path:
    """Download CSV/plain file if not already cached."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 10_000:
        print(f"[download] Cached: {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)")
        return dest

    tmp_dest = dest.with_suffix(dest.suffix + ".part")
    print(f"[download] Fetching {dest.name}...")
    req = urllib.request.Request(url, headers={"User-Agent": "SmartRecommenderBot/3.0"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp, tmp_dest.open("wb") as out:
            shutil.copyfileobj(resp, out, length=512 * 1024)
        shutil.move(str(tmp_dest), str(dest))
        print(f"[download] Done: {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)")
        return dest
    except Exception as exc:
        if tmp_dest.exists():
            tmp_dest.unlink(missing_ok=True)
        print(f"[download] WARNING failed {url}: {exc}", file=sys.stderr)
        raise


def download_bounded_gzip(url: str, dest: Path, max_mb: float) -> Path:
    """Stream up to `max_mb` compressed bytes from a .gz URL and write a clean valid .gz file."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if _verify_gzip(dest):
        print(f"[download] Cached: {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)")
        return dest

    max_bytes = int(max_mb * 1024 * 1024)
    tmp_dest = dest.with_suffix(dest.suffix + ".part.gz")
    print(f"[download] Streaming {dest.name} (cap {max_mb:.0f} MB)...")

    req = urllib.request.Request(url, headers={"User-Agent": "SmartRecommenderBot/3.0"})
    dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
    got_bytes = 0
    buf = b""

    try:
        with urllib.request.urlopen(req, timeout=120) as resp, gzip.open(tmp_dest, "wb") as gz_out:
            while got_bytes < max_bytes:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                got_bytes += len(chunk)
                try:
                    buf += dec.decompress(chunk)
                except zlib.error:
                    break
                lines = buf.split(b"\n")
                buf = lines.pop()
                if lines:
                    gz_out.write(b"\n".join(lines) + b"\n")
        shutil.move(str(tmp_dest), str(dest))
        if not _verify_gzip(dest):
            raise ValueError(f"Gzip verification failed for {dest}")
        print(f"[download] Done: {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)")
        return dest
    except Exception as exc:
        if tmp_dest.exists():
            tmp_dest.unlink(missing_ok=True)
        print(f"[download] WARNING on {url}: {exc}", file=sys.stderr)
        raise


def download_shopify_catalogue(dest: Path, target_rows: int = 1000) -> Path:
    """Fetch Shopify/product-catalogue sample rows via Hugging Face datasets-server API."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 10_000:
        print(f"[download] Cached: {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)")
        return dest

    rows: list[dict] = []
    offset = 0
    while len(rows) < target_rows:
        batch = min(100, target_rows - len(rows))
        url = (
            "https://datasets-server.huggingface.co/rows"
            f"?dataset=Shopify%2Fproduct-catalogue&config=default&split=test&offset={offset}&length={batch}"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "SmartRecommenderBot/3.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.load(resp)
        chunk = [r["row"] for r in data.get("rows", []) if "row" in r]
        if not chunk:
            break
        rows.extend(chunk)
        offset += len(chunk)

    dest.write_text(json.dumps(rows), encoding="utf-8")
    print(f"[download] Done: {dest.name} ({len(rows)} Shopify products)")
    return dest


def download_icecat_github(files: list[str], dest: Path) -> Path:
    """Download Icecat electronics NDJSON sample files via GitHub Contents API."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 5_000:
        print(f"[download] Cached: {dest.name} ({dest.stat().st_size / 1e3:.1f} KB)")
        return dest

    all_records: list[dict] = []
    for fname in files:
        api_url = f"https://api.github.com/repos/alexander-marquardt/icecat-harvester/contents/data/sample-data/{fname}"
        req = urllib.request.Request(api_url, headers={"User-Agent": "SmartRecommenderBot/3.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.load(resp)
        raw_text = base64.b64decode(payload["content"]).decode("utf-8", "ignore")
        for line in raw_text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                all_records.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    dest.write_text("\n".join(json.dumps(r) for r in all_records), encoding="utf-8")
    print(f"[download] Done: {dest.name} ({len(all_records)} Icecat electronics items)")
    return dest


def main() -> None:
    cfg = load_config()
    ds = cfg["dataset"]
    raw_dir = resolve_path(ds["raw_dir"])
    raw_dir.mkdir(parents=True, exist_ok=True)

    gz_tasks: list[tuple[str, Path, float]] = []
    for cat in ds["categories"]:
        key = cat["key"]
        rev_ext = ".csv.gz" if cat["reviews_format"] == "csv" else ".jsonl.gz"
        gz_tasks.append((cat["reviews_url"], raw_dir / f"{key}{rev_ext}", float(cat["max_reviews_mb"])))
        gz_tasks.append((cat["meta_url"], raw_dir / f"meta_{key}.jsonl.gz", float(cat["max_meta_mb"])))

    indian_cfg = ds.get("indian_catalogs", {})
    plain_tasks: list[tuple[str, Path]] = []
    if indian_cfg.get("flipkart_url"):
        plain_tasks.append((indian_cfg["flipkart_url"], raw_dir / "flipkart_products.csv"))
    if indian_cfg.get("myntra_url"):
        plain_tasks.append((indian_cfg["myntra_url"], raw_dir / "myntra_products.csv"))

    extra = ds.get("extra_sources", {})
    if extra.get("twin14m_products_url"):
        plain_tasks.append((extra["twin14m_products_url"], raw_dir / "twin14m_products.parquet"))
    if extra.get("twin14m_orders_url"):
        plain_tasks.append((extra["twin14m_orders_url"], raw_dir / "twin14m_orders.parquet"))
    if extra.get("twin14m_order_items_url"):
        plain_tasks.append((extra["twin14m_order_items_url"], raw_dir / "twin14m_order_items.parquet"))

    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(download_bounded_gzip, u, p, mb) for u, p, mb in gz_tasks]
        futs.extend(pool.submit(download_plain_file, u, p) for u, p in plain_tasks)
        if extra.get("shopify_catalogue_rows"):
            futs.append(
                pool.submit(
                    download_shopify_catalogue,
                    raw_dir / "shopify_catalogue.json",
                    int(extra["shopify_catalogue_rows"]),
                )
            )
        if extra.get("icecat_files"):
            futs.append(
                pool.submit(
                    download_icecat_github,
                    list(extra["icecat_files"]),
                    raw_dir / "icecat_electronics.ndjson",
                )
            )
        failures = 0
        for fut in as_completed(futs):
            try:
                fut.result()
            except Exception:
                failures += 1

    if failures == len(futs):
        print(MANUAL_INSTRUCTIONS.format(raw_dir=raw_dir), file=sys.stderr)
        raise RuntimeError("All dataset downloads failed.")
    print(f"[download] Multi-source dataset downloads complete (non-fatal skips: {failures}).")


if __name__ == "__main__":
    main()
