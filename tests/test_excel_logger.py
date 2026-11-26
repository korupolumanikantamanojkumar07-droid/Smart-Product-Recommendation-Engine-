"""Concurrent and edge-case unit tests for RealTimeExcelLogger."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import openpyxl

from api.excel_logger import RealTimeExcelLogger, SHEET_SPECS


def test_excel_logger_concurrent_writes_and_sheets(tmp_path: Path) -> None:
    excel_file = tmp_path / "activity_log.xlsx"
    sqlite_file = tmp_path / "backup.db"
    csv_dir = tmp_path / "csv"

    logger = RealTimeExcelLogger(
        excel_path=excel_file,
        sqlite_path=sqlite_file,
        csv_dir=csv_dir,
        flush_interval=0.1,
        flush_batch_size=50,
    )
    logger.start()

    def worker(idx: int) -> None:
        uid = f"U_{idx}"
        logger.log_user(uid, f"User {idx}", f"user{idx}@example.com")
        logger.log_sign_event(f"SE_{idx}", uid, "sign-in", "PyTestBrowser", "192.168.1.42")
        logger.log_interaction(f"INT_{idx}", uid, f"PROD_{idx % 5}", "add-to-cart", 3.0, "ses-1")
        logger.log_recommendation(uid, "hybrid", ["PROD_1", "PROD_2"], [0.95, 0.88], "yes")
        logger.log_order(f"ORD_{idx}", uid, ["PROD_1"], 24.5)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(worker, range(40)))

    logger.stop()

    assert excel_file.exists()
    wb = openpyxl.load_workbook(excel_file)
    for sheet in list(SHEET_SPECS.keys()) + ["Summary"]:
        assert sheet in wb.sheetnames

    assert wb["Users"].max_row == 41  # header + 40 users
    assert wb["Sign_Events"].max_row == 41
    assert wb["Interactions"].max_row == 41
    assert wb["Recommendations_Log"].max_row == 41
    assert wb["Orders"].max_row == 41
    # Verify anonymized IP
    assert str(wb["Sign_Events"].cell(row=2, column=6).value).endswith(".xxx")
    # Verify Summary formulas present
    assert str(wb["Summary"].cell(row=2, column=2).value).startswith("=")
    wb.close()

    counts = logger.get_summary_counts()
    assert counts["users"] == 40
    assert counts["orders"] == 40


def test_excel_logger_recovers_from_corrupt_file(tmp_path: Path) -> None:
    excel_file = tmp_path / "activity_log.xlsx"
    excel_file.write_bytes(b"not-a-valid-xlsx-zip-stream")

    logger = RealTimeExcelLogger(
        excel_path=excel_file,
        sqlite_path=tmp_path / "backup.db",
        csv_dir=tmp_path / "csv",
    )
    logger.log_user("U_REC", "Recover", "rec@example.com")
    logger.flush()

    wb = openpyxl.load_workbook(excel_file)
    assert wb["Users"].max_row == 2
    wb.close()
    backups = list(tmp_path.glob("*.corrupt.*.xlsx"))
    assert len(backups) == 1
