from __future__ import annotations

import hashlib
import json
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen

from ma_engine import MarketAnalysisRuntime
from tools.local_server import create_server
from tools.research_archive import ResearchRunArchive

from ma_engine import (
    StrategyCatalogEntry, StrategyLicenseStatus, StrategyReviewStatus,
    ThresholdStrategy, build_strategy_catalog,
)
from tools.adaptive_multi_symbol_strategy_selector_v624 import (
    SCHEMA,
    evaluate_adaptive_multi_symbol_strategy_selection_v624,
    materialize_reviewed_strategy_catalogue_v624,
)


FIELDS = (
    "instrument_id", "ticker", "venue_mic", "timestamp_utc", "interval",
    "open", "high", "low", "close", "volume", "adjustment_mode",
)


def csv_for(symbol, values, start_offset_minutes=0):
    output = [",".join(FIELDS)]
    start = datetime(2026, 12, 1, 14, 30, tzinfo=timezone.utc) + timedelta(minutes=start_offset_minutes)
    for index, value in enumerate(values):
        stamp = (start + timedelta(minutes=5 * index)).isoformat().replace("+00:00", "Z")
        output.append(",".join([
            symbol + ".XNAS", symbol, "XNAS", stamp, "5m",
            str(value), str(value), str(value), str(value), "100", "UNKNOWN",
        ]))
    return ("\n".join(output) + "\n").encode("utf-8")


def catalogue():
    strategy = ThresholdStrategy("threshold-10", Decimal("10"))
    return build_strategy_catalog([StrategyCatalogEntry(
        strategy, origin="local", source_ref="reviewed-test-receipt",
        license_status=StrategyLicenseStatus.CONFIRMED_RESEARCH,
        review_status=StrategyReviewStatus.ACCEPTED,
    )])


def catalogue_status():
    return {
        "schema": "STRATEGY_CATALOG_IMPORT_STATUS_V1",
        "catalogue_configured": True,
        "catalogue_status": "REVIEWED_WITH_RESEARCH_CANDIDATES",
        "entries": [{
            "strategy_id": "threshold-10",
            "implementation": "ThresholdStrategy",
            "parameters": {"threshold": "10"},
            "definition_sha256": catalogue().entry_for("threshold-10").fingerprint,
            "origin": "local",
            "source_ref": "reviewed-test-receipt",
            "license_status": "CONFIRMED_RESEARCH",
            "review_status": "ACCEPTED",
            "eligible_for_research": True,
            "source_reviewed": True,
            "license_evidence_reviewed": True,
        }],
    }


class V624AdaptiveMultiSymbolSelectionTests(unittest.TestCase):
    def test_materializer_uses_only_reviewed_licensed_entries(self):
        status = catalogue_status()
        status["entries"].append({
            **status["entries"][0],
            "strategy_id": "pending",
            "review_status": "PENDING",
            "eligible_for_research": False,
        })
        built = materialize_reviewed_strategy_catalogue_v624(status)
        self.assertIsNotNone(built)
        self.assertEqual(built.accepted_count, 1)
        self.assertEqual(built.entries[0].strategy_id, "threshold-10")

    def test_materializer_refuses_unreviewed_or_unknown_license_entries(self):
        status = catalogue_status()
        status["entries"][0]["source_reviewed"] = False
        status["entries"][0]["eligible_for_research"] = False
        self.assertIsNone(materialize_reviewed_strategy_catalogue_v624(status))
        self.assertIsNone(materialize_reviewed_strategy_catalogue_v624({
            "schema": "STRATEGY_CATALOG_IMPORT_STATUS_V1",
            "catalogue_configured": False,
            "entries": [],
        }))

    def test_definition_fingerprint_mismatch_withholds_catalogue(self):
        status = catalogue_status()
        status["entries"][0]["definition_sha256"] = "0" * 64
        self.assertIsNone(materialize_reviewed_strategy_catalogue_v624(status))

    def test_no_approved_catalogue_is_fail_closed(self):
        raw = {
            "AAA": csv_for("AAA", [12, 8] * 45),
            "BBB": csv_for("BBB", [12, 8] * 45),
        }
        result = evaluate_adaptive_multi_symbol_strategy_selection_v624(
            raw_csv_by_symbol=raw, catalogue=None,
            catalogue_status={"catalogue_status": "REVIEWED_NO_RESEARCH_CANDIDATES"},
        )
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["status"], "SELECTION_WITHHELD_NO_APPROVED_CATALOGUE")
        self.assertFalse(result["strategy_approved"])
        self.assertFalse(result["paper_order_submission_enabled"])
        self.assertFalse(result["live_trading_enabled"])

    def test_three_stage_walk_forward_uses_distinct_chronological_windows(self):
        values = [12, 8] * 45
        raw = {
            "AAA": csv_for("AAA", values),
            "BBB": csv_for("BBB", values),
        }
        hashes = {symbol: hashlib.sha256(data).hexdigest() for symbol, data in raw.items()}
        result = evaluate_adaptive_multi_symbol_strategy_selection_v624(
            raw_csv_by_symbol=raw, catalogue=catalogue(),
            catalogue_status=catalogue_status(), source_csv_sha256=hashes,
        )
        self.assertEqual(result["status"], "RESEARCH_CANDIDATE_PASSED_THREE_STAGE_OUT_OF_SAMPLE")
        self.assertEqual(result["development"]["bar_count"], 54)
        self.assertEqual(result["validation"]["bar_count"], 18)
        self.assertEqual(result["final_holdout"]["bar_count"], 18)
        self.assertTrue(result["validation"]["passed"])
        self.assertTrue(result["final_holdout"]["passed"])
        self.assertEqual(result["final_holdout"]["turnover"], "UNKNOWN_NOT_RELIABLY_MEASURED")
        self.assertEqual(result["provisional_research_leader"]["strategy_id"], "threshold-10")
        self.assertFalse(result["provisional_research_leader"]["eligible_for_promotion"])
        self.assertEqual(result["source_csv_sha256"], hashes)
        self.assertNotIn("instrument_id", json.dumps(result))
        self.assertNotIn("timestamp_utc", json.dumps(result))
        self.assertFalse(result["dataset_admitted"])
        self.assertFalse(result["strategy_approved"])
        self.assertFalse(result["strategy_promotion_authorized"])
        self.assertFalse(result["paper_order_submission_enabled"])
        self.assertFalse(result["live_trading_enabled"])

    def test_read_only_http_endpoint_exposes_latest_selection_status(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = ResearchRunArchive(root / "archive")
            dashboard = root / "index.html"
            dashboard.write_text("<html></html>", encoding="utf-8")
            server = create_server(
                MarketAnalysisRuntime(), dashboard, port=0,
                research_archive=archive,
            )
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            url = (
                "http://127.0.0.1:"
                + str(server.server_address[1])
                + "/api/adaptive-multi-symbol-selection-v624"
            )
            try:
                with urlopen(url, timeout=10) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                self.assertEqual(payload["schema"], "ADAPTIVE_MULTI_SYMBOL_SELECTION_STATUS_V624")
                self.assertEqual(payload["status"], "NO_ARCHIVED_MULTI_SYMBOL_BUNDLE")
                self.assertFalse(payload["dataset_admitted"])
                self.assertFalse(payload["paper_order_submission_enabled"])
                self.assertFalse(payload["live_trading_enabled"])
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)

    def test_strategy_intelligence_surfaces_v624_read_only_summary(self):
        page = (
            Path(__file__).resolve().parents[1]
            / "apps" / "research-command-center" / "strategy-intelligence.html"
        )
        html = page.read_text(encoding="utf-8")
        self.assertIn('id="v624-adaptive-panel"', html)
        self.assertIn('/api/adaptive-multi-symbol-selection-v624', html)
        self.assertIn('refreshV624()', html)
        self.assertIn("Final holdout return", html)
        self.assertIn("Matched benchmark return", html)

    def test_insufficient_history_and_grid_mismatch_withhold_selection(self):
        short = {
            "AAA": csv_for("AAA", [12, 8] * 6),
            "BBB": csv_for("BBB", [12, 8] * 6),
        }
        result = evaluate_adaptive_multi_symbol_strategy_selection_v624(
            raw_csv_by_symbol=short, catalogue=catalogue(),
        )
        self.assertEqual(result["status"], "SELECTION_WITHHELD_INSUFFICIENT_TEMPORAL_DEPTH")
        mismatch = {
            "AAA": csv_for("AAA", [12, 8] * 45),
            "BBB": csv_for("BBB", [12, 8] * 45, start_offset_minutes=5),
        }
        result = evaluate_adaptive_multi_symbol_strategy_selection_v624(
            raw_csv_by_symbol=mismatch, catalogue=catalogue(),
        )
        self.assertEqual(result["status"], "SELECTION_WITHHELD_INVALID_DATA")
        self.assertEqual(result["reason"], "SYNCHRONIZED_TIMESTAMP_GRID_REQUIRED")


if __name__ == "__main__":
    unittest.main()
