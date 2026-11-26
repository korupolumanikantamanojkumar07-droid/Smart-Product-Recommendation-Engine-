"""Thread-safe, non-blocking real-time Excel (.xlsx) activity logger with SQLite & CSV backup.

Writes every sign-up, sign-in, sign-out, interaction, recommendation impression, and order
to `data/logs/activity_log.xlsx` within ~1 second via a background writer thread.
Handles concurrent requests, locked/open Excel files, file rotation (>50k rows), and recovery.
"""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import csv
import fcntl
import os
from pathlib import Path
import queue
import shutil
import sqlite3
import threading
import time
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from config_loader import load_config, resolve_path

SHEET_SPECS: dict[str, list[str]] = {
    "Users": ["user_id", "name", "email", "signup_timestamp"],
    "Sign_Events": ["event_id", "user_id", "event", "timestamp", "device_browser", "ip_anonymized"],
    "Interactions": ["event_id", "user_id", "product_id", "event_type", "value", "timestamp", "session_id"],
    "Recommendations_Log": ["user_id", "model_used", "recommended_product_ids", "scores", "timestamp", "clicked"],
    "Orders": ["order_id", "user_id", "product_ids", "total", "timestamp"],
}

SUMMARY_FORMULAS = [
    ("Total Users", '=MAX(0, COUNTA(Users!A:A)-1)'),
    ("Total Sign-Ins", '=COUNTIF(Sign_Events!C:C, "sign-in")'),
    ("Total Sign-Ups", '=COUNTIF(Sign_Events!C:C, "sign-up")'),
    ("Total Interactions", '=MAX(0, COUNTA(Interactions!A:A)-1)'),
    ("Total Purchases (Events)", '=COUNTIF(Interactions!D:D, "purchase")'),
    ("Total Orders", '=MAX(0, COUNTA(Orders!A:A)-1)'),
    ("Gross Order Revenue (INR ₹)", '=SUM(Orders!D:D)'),
    ("Recommendation Impressions", '=MAX(0, COUNTA(Recommendations_Log!A:A)-1)'),
    ("Recommendation Clicks", '=COUNTIF(Recommendations_Log!F:F, "yes")'),
]

HEADER_FILL = PatternFill(start_color="312E81", end_color="312E81", fill_type="solid")
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
SUMMARY_FILL = PatternFill(start_color="EEF2FF", end_color="EEF2FF", fill_type="solid")


def utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def anonymize_ip(ip: str | None) -> str:
    if not ip:
        return "0.0.0.x"
    if "." in ip:
        parts = ip.split(".")
        if len(parts) == 4:
            return f"{parts[0]}.{parts[1]}.{parts[2]}.xxx"
    if ":" in ip:
        return ip.rsplit(":", 1)[0] + ":xxxx"
    return "anonymized"


class RealTimeExcelLogger:
    """Queued background Excel writer with SQLite + CSV mirrors, file locking, and rotation."""

    def __init__(
        self,
        excel_path: Path | None = None,
        sqlite_path: Path | None = None,
        csv_dir: Path | None = None,
        flush_interval: float | None = None,
        flush_batch_size: int | None = None,
        max_rows_before_rotate: int | None = None,
    ) -> None:
        cfg = load_config()["excel_logger"]
        self.excel_path = Path(excel_path) if excel_path else resolve_path(cfg["excel_path"])
        self.sqlite_path = Path(sqlite_path) if sqlite_path else resolve_path(cfg["sqlite_backup_path"])
        self.csv_dir = Path(csv_dir) if csv_dir else resolve_path(cfg["csv_backup_dir"])
        self.flush_interval = float(flush_interval if flush_interval is not None else cfg["flush_interval_seconds"])
        self.flush_batch_size = int(flush_batch_size if flush_batch_size is not None else cfg["flush_batch_size"])
        self.max_rows_before_rotate = int(
            max_rows_before_rotate if max_rows_before_rotate is not None else cfg["max_rows_before_rotate"]
        )

        self.excel_path.parent.mkdir(parents=True, exist_ok=True)
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self.csv_dir.mkdir(parents=True, exist_ok=True)

        self._queue: queue.Queue[tuple[str, list[Any]]] = queue.Queue()
        self._pending_fallback: list[tuple[str, list[Any]]] = []
        self._file_lock = threading.RLock()
        self._recent_feed: deque[dict[str, Any]] = deque(maxlen=100)
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None

        self._init_sqlite()
        self._ensure_workbook()
        self._hydrate_recent_feed()

    def start(self) -> None:
        if self._worker is None or not self._worker.is_alive():
            self._stop_event.clear()
            self._worker = threading.Thread(target=self._run_loop, name="excel-logger-thread", daemon=True)
            self._worker.start()

    def stop(self, timeout: float = 3.0) -> None:
        self._stop_event.set()
        if self._worker and self._worker.is_alive():
            self._worker.join(timeout=timeout)
        self.flush()

    def _init_sqlite(self) -> None:
        with self._file_lock, sqlite3.connect(self.sqlite_path) as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS Users (
                    user_id TEXT, name TEXT, email TEXT, signup_timestamp TEXT
                )"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS Sign_Events (
                    event_id TEXT, user_id TEXT, event TEXT, timestamp TEXT, device_browser TEXT, ip_anonymized TEXT
                )"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS Interactions (
                    event_id TEXT, user_id TEXT, product_id TEXT, event_type TEXT, value REAL, timestamp TEXT, session_id TEXT
                )"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS Recommendations_Log (
                    user_id TEXT, model_used TEXT, recommended_product_ids TEXT, scores TEXT, timestamp TEXT, clicked TEXT
                )"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS Orders (
                    order_id TEXT, user_id TEXT, product_ids TEXT, total REAL, timestamp TEXT
                )"""
            )
            conn.commit()

    def _style_sheet(self, ws: openpyxl.worksheet.worksheet.Worksheet, headers: list[str]) -> None:
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(1, ws.max_row)}"
        for col_idx, header in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col_idx)
            cell.value = header
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL
            cell.alignment = Alignment(horizontal="left", vertical="center")
            col_letter = get_column_letter(col_idx)
            width = max(len(header) + 6, 18)
            if "id" in header.lower() or "timestamp" in header.lower():
                width = max(width, 26)
            if "recommended_product_ids" in header or "scores" in header:
                width = 40
            ws.column_dimensions[col_letter].width = width
        ws.row_dimensions[1].height = 24

    def _build_fresh_workbook(self) -> openpyxl.Workbook:
        wb = openpyxl.Workbook()
        # Remove default sheet after creating ours
        default_ws = wb.active
        for sheet_name, headers in SHEET_SPECS.items():
            ws = wb.create_sheet(title=sheet_name)
            ws.append(headers)
            self._style_sheet(ws, headers)

        summary_ws = wb.create_sheet(title="Summary")
        summary_ws.append(["Metric", "Live Value", "Last Updated (UTC)"])
        self._style_sheet(summary_ws, ["Metric", "Live Value", "Last Updated (UTC)"])
        summary_ws.column_dimensions["A"].width = 32
        summary_ws.column_dimensions["B"].width = 20
        summary_ws.column_dimensions["C"].width = 28

        now_str = utc_iso()
        for idx, (label, formula) in enumerate(SUMMARY_FORMULAS, start=2):
            summary_ws.cell(row=idx, column=1, value=label).font = Font(bold=True)
            val_cell = summary_ws.cell(row=idx, column=2, value=formula)
            val_cell.fill = SUMMARY_FILL
            val_cell.font = Font(bold=True, color="1E1B4B")
            if "Revenue" in label:
                val_cell.number_format = "₹#,##0.00"
            summary_ws.cell(row=idx, column=3, value=now_str if idx == 2 else "")

        wb.remove(default_ws)
        return wb

    def _ensure_workbook(self) -> None:
        with self._file_lock:
            if self.excel_path.exists():
                try:
                    wb = openpyxl.load_workbook(self.excel_path)
                    missing = [s for s in list(SHEET_SPECS.keys()) + ["Summary"] if s not in wb.sheetnames]
                    if not missing:
                        wb.close()
                        return
                    wb.close()
                except Exception:
                    corrupt_backup = self.excel_path.with_suffix(f".corrupt.{int(time.time())}.xlsx")
                    shutil.move(str(self.excel_path), str(corrupt_backup))

            wb = self._build_fresh_workbook()
            tmp = self.excel_path.with_suffix(".tmp.xlsx")
            wb.save(tmp)
            wb.close()
            tmp.replace(self.excel_path)

    def _hydrate_recent_feed(self) -> None:
        """Load latest interactions & sign events from SQLite on startup for the live UI feed."""
        try:
            with sqlite3.connect(self.sqlite_path) as conn:
                rows = conn.execute(
                    """SELECT 'Interaction' AS category, user_id, event_type AS action, product_id AS detail, value, timestamp
                       FROM Interactions
                       UNION ALL
                       SELECT 'Auth' AS category, user_id, event AS action, device_browser AS detail, 0.0 AS value, timestamp
                       FROM Sign_Events
                       UNION ALL
                       SELECT 'Order' AS category, user_id, 'checkout' AS action, order_id AS detail, total AS value, timestamp
                       FROM Orders
                       ORDER BY timestamp DESC LIMIT 40"""
                ).fetchall()
            for cat, uid, action, detail, val, ts in reversed(rows):
                self._recent_feed.append(
                    {
                        "category": cat,
                        "user_id": uid,
                        "action": action,
                        "detail": detail,
                        "value": val,
                        "timestamp": ts,
                    }
                )
        except Exception:
            pass

    def log_event(self, sheet_name: str, row: list[Any], feed_item: dict[str, Any] | None = None) -> None:
        """Enqueue a row for non-blocking write to Excel + SQLite + CSV."""
        if sheet_name not in SHEET_SPECS:
            raise ValueError(f"Unknown Excel sheet: {sheet_name}")
        self._queue.put((sheet_name, row))
        if feed_item:
            self._recent_feed.append(feed_item)

    def log_user(self, user_id: str, name: str, email: str, signup_timestamp: str | None = None) -> None:
        ts = signup_timestamp or utc_iso()
        self.log_event("Users", [user_id, name, email, ts])

    def log_sign_event(
        self,
        event_id: str,
        user_id: str,
        event: str,
        device_browser: str = "WebBrowser",
        ip: str | None = None,
        timestamp: str | None = None,
    ) -> None:
        ts = timestamp or utc_iso()
        anon = anonymize_ip(ip)
        self.log_event(
            "Sign_Events",
            [event_id, user_id, event, ts, device_browser[:80], anon],
            feed_item={
                "category": "Auth",
                "user_id": user_id,
                "action": event,
                "detail": device_browser[:40],
                "value": 0,
                "timestamp": ts,
            },
        )

    def log_interaction(
        self,
        event_id: str,
        user_id: str,
        product_id: str,
        event_type: str,
        value: float,
        session_id: str = "web-session",
        timestamp: str | None = None,
    ) -> None:
        ts = timestamp or utc_iso()
        self.log_event(
            "Interactions",
            [event_id, user_id, product_id, event_type, round(float(value), 3), ts, session_id],
            feed_item={
                "category": "Interaction",
                "user_id": user_id,
                "action": event_type,
                "detail": product_id,
                "value": round(float(value), 2),
                "timestamp": ts,
            },
        )

    def log_recommendation(
        self,
        user_id: str,
        model_used: str,
        recommended_product_ids: list[str],
        scores: list[float],
        clicked: str = "no",
        timestamp: str | None = None,
    ) -> None:
        ts = timestamp or utc_iso()
        pids_str = ", ".join(recommended_product_ids[:10])
        scores_str = ", ".join(f"{s:.3f}" for s in scores[:10])
        self.log_event(
            "Recommendations_Log",
            [user_id, model_used, pids_str, scores_str, ts, clicked],
        )

    def log_order(
        self,
        order_id: str,
        user_id: str,
        product_ids: list[str],
        total: float,
        timestamp: str | None = None,
    ) -> None:
        ts = timestamp or utc_iso()
        self.log_event(
            "Orders",
            [order_id, user_id, ", ".join(product_ids), round(float(total), 2), ts],
            feed_item={
                "category": "Order",
                "user_id": user_id,
                "action": "purchase",
                "detail": f"{order_id} ({len(product_ids)} items)",
                "value": round(float(total), 2),
                "timestamp": ts,
            },
        )

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            time.sleep(self.flush_interval)
            self.flush()

    def _write_sqlite_and_csv(self, batch: list[tuple[str, list[Any]]]) -> None:
        with sqlite3.connect(self.sqlite_path) as conn:
            for sheet, row in batch:
                placeholders = ", ".join("?" for _ in row)
                conn.execute(f"INSERT INTO {sheet} VALUES ({placeholders})", row)
            conn.commit()

        by_sheet: dict[str, list[list[Any]]] = {}
        for sheet, row in batch:
            by_sheet.setdefault(sheet, []).append(row)
        for sheet, rows in by_sheet.items():
            csv_path = self.csv_dir / f"{sheet}.csv"
            write_header = not csv_path.exists()
            with csv_path.open("a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                if write_header:
                    writer.writerow(SHEET_SPECS[sheet])
                writer.writerows(rows)

    def _rotate_if_needed(self, wb: openpyxl.Workbook) -> openpyxl.Workbook:
        total_rows = sum(max(0, wb[s].max_row - 1) for s in SHEET_SPECS if s in wb.sheetnames)
        if total_rows < self.max_rows_before_rotate:
            return wb
        archive_path = self.excel_path.with_name(f"activity_log_{int(time.time())}.xlsx")
        wb.save(archive_path)
        wb.close()
        return self._build_fresh_workbook()

    def flush(self) -> int:
        """Drain queued rows and atomically persist them to Excel, SQLite, and CSV."""
        batch: list[tuple[str, list[Any]]] = []
        if self._pending_fallback:
            batch.extend(self._pending_fallback)
            self._pending_fallback.clear()

        while len(batch) < max(self.flush_batch_size * 4, 200):
            try:
                batch.append(self._queue.get_nowait())
            except queue.Empty:
                break

        if not batch:
            return 0

        with self._file_lock:
            self._write_sqlite_and_csv(batch)

            lock_path = self.excel_path.with_suffix(".lock")
            with lock_path.open("w") as lf:
                fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
                try:
                    self._ensure_workbook()
                    wb = None
                    for attempt in range(3):
                        try:
                            wb = openpyxl.load_workbook(self.excel_path)
                            break
                        except PermissionError:
                            time.sleep(0.15 * (attempt + 1))

                    if wb is None:
                        # File is locked externally (e.g., open in Excel): queue to merge & temp file
                        self._pending_fallback.extend(batch)
                        pending_xlsx = self.excel_path.with_name("activity_log_pending.xlsx")
                        pwb = self._build_fresh_workbook()
                        for s, r in batch:
                            pwb[s].append(r)
                        pwb.save(pending_xlsx)
                        pwb.close()
                        return 0

                    wb = self._rotate_if_needed(wb)
                    for sheet, row in batch:
                        ws = wb[sheet]
                        ws.append(row)
                        headers = SHEET_SPECS[sheet]
                        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{ws.max_row}"

                    if "Summary" in wb.sheetnames:
                        wb["Summary"].cell(row=2, column=3, value=utc_iso())

                    tmp_path = self.excel_path.with_suffix(".tmp.xlsx")
                    wb.save(tmp_path)
                    wb.close()
                    os.replace(tmp_path, self.excel_path)
                except PermissionError:
                    self._pending_fallback.extend(batch)
                    return 0
                finally:
                    fcntl.flock(lf.fileno(), fcntl.LOCK_UN)

        return len(batch)

    def get_recent_activity(self, limit: int = 30) -> list[dict[str, Any]]:
        return list(reversed(list(self._recent_feed)[-limit:]))

    def get_summary_counts(self) -> dict[str, Any]:
        """Return live counts & funnel metrics from SQLite backup for instant dashboard queries."""
        with self._file_lock, sqlite3.connect(self.sqlite_path) as conn:
            users = conn.execute("SELECT COUNT(*) FROM Users").fetchone()[0]
            sign_ins = conn.execute("SELECT COUNT(*) FROM Sign_Events WHERE event='sign-in'").fetchone()[0]
            sign_ups = conn.execute("SELECT COUNT(*) FROM Sign_Events WHERE event='sign-up'").fetchone()[0]
            interactions = conn.execute("SELECT COUNT(*) FROM Interactions").fetchone()[0]
            views = conn.execute("SELECT COUNT(*) FROM Interactions WHERE event_type IN ('view','click')").fetchone()[0]
            carts = conn.execute("SELECT COUNT(*) FROM Interactions WHERE event_type='add-to-cart'").fetchone()[0]
            purchases = conn.execute("SELECT COUNT(*) FROM Interactions WHERE event_type='purchase'").fetchone()[0]
            orders = conn.execute("SELECT COUNT(*), COALESCE(SUM(total), 0.0) FROM Orders").fetchone()
            recs_logged = conn.execute("SELECT COUNT(*) FROM Recommendations_Log").fetchone()[0]
            recs_clicked = conn.execute("SELECT COUNT(*) FROM Recommendations_Log WHERE clicked='yes'").fetchone()[0]

        return {
            "users": int(users),
            "sign_ins": int(sign_ins),
            "sign_ups": int(sign_ups),
            "interactions": int(interactions),
            "funnel": {
                "views": int(views),
                "add_to_cart": int(carts),
                "purchases": int(purchases),
            },
            "orders": int(orders[0]),
            "revenue": round(float(orders[1] or 0.0), 2),
            "recommendations_logged": int(recs_logged),
            "recommendations_clicked": int(recs_clicked),
            "excel_file": str(self.excel_path),
            "excel_exists": self.excel_path.exists(),
            "excel_size_kb": round(self.excel_path.stat().st_size / 1024.0, 1) if self.excel_path.exists() else 0.0,
        }
