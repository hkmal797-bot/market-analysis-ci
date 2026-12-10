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
from unittest.mock import patch

from ma_engine import MarketAnalysisRuntime
from tools.local_server import create_server
from tools.research_archive import ResearchRunArchive
from tools.twelvedata_multi_symbol_bundle_v622 import (
    SCHEMA as V622_SCHEMA,
    import_multi_symbol_bundle_v622,
)
from tools.twelvedata_multi_symbol_portfolio_replay_v621 import (
    FIELDS as V621_FIELDS,
    replay_multi_symbol_portfolio_v621,
)

from ma_engine import (
    StrategyCatalogEntry, StrategyLicenseStatus, StrategyReviewStatus,
    ThresholdStrategy, build_strategy_catalog,
)
from tools.adaptive_multi_symbol_strategy_selector_v624 import (
    SCHEMA,
    evaluate_adaptive_multi_symbol_strategy_selection_v624,
    materialize_reviewed_strategy_catalogue_v624,
    build_adaptive_multi_symbol_selection_status_v624,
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


class MemoryArchive:
    def __init__(self):
        self.items = {}

    def store(self, *, run_id, run_type, archived_at, result):
        envelope = {
            "run_id": run_id, "run_type": run_type,
            "archived_at": archived_at, "result": result,
        }
        digest = hashlib.sha256(json.dumps(
            envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        ).encode("utf-8")).hexdigest()
        self.items[run_id] = {"sha256": digest, **envelope}
        return {"sha256": digest}

    def read(self, run_id):
        return self.items[run_id]

    def list_runs(self, limit=100):
        return tuple({
            "run_id": item["run_id"],
            "run_type": item["run_type"],
            "archived_at": item["archived_at"],
        } for item in list(self.items.values())[-limit:])


def v622_request():
    return {
        "schema": V622_SCHEMA,
        "tickers": ["AAA", "BBB"],
        "exchange": "NASDAQ",
        "mic_code": "XNAS",
        "start_date": "2026-12-01",
        "end_date": "2026-12-01",
        "confirm_internal_noncommercial": True,
        "confirm_raw_data_purge": True,
    }


class V624AdaptiveMultiSymbolSelectionTests(unittest.TestCase):
    def test_v621_retains_daily_loss_guard_hit_even_after_later_session_reset(self):
        stamps = [
            "2026-12-01T14:30:00Z",
            "2026-12-01T14:35:00Z",
            "2026-12-02T14:30:00Z",
            "2026-12-03T14:30:00Z",
        ]
        points = [
            ("10", "10", "10", "10"),
            ("10", "10", "10", "10"),
            ("5", "10", "5", "10"),
            ("10", "10", "10", "10"),
        ]

        def gap_csv(symbol):
            rows = [",".join(V621_FIELDS)]
            for stamp, (opening, high, low, close) in zip(stamps, points):
                rows.append(",".join([
                    symbol + ".XNAS", symbol, "XNAS", stamp, "5m",
                    opening, high, low, close, "100", "UNKNOWN",
                ]))
            return ("\n".join(rows) + "\n").encode("utf-8")

        strategy = ThresholdStrategy("threshold-guard", Decimal("1"))
        catalogue_value = build_strategy_catalog([StrategyCatalogEntry(
            strategy, origin="local", source_ref="daily-gap-test",
            license_status=StrategyLicenseStatus.CONFIRMED_RESEARCH,
            review_status=StrategyReviewStatus.ACCEPTED,
        )])
        report = replay_multi_symbol_portfolio_v621(
            {"AAA": gap_csv("AAA"), "BBB": gap_csv("BBB")},
            catalogue=catalogue_value,
            strategy_ids_by_symbol={"AAA": "threshold-guard", "BBB": "threshold-guard"},
            max_daily_loss="0.05",
            max_drawdown="0.10",
        )
        self.assertEqual(report["status"], "MULTI_SYMBOL_REPLAY_COMPLETED_DIAGNOSTIC_ONLY")
        self.assertTrue(report["risk_guards"]["daily_loss_guard_triggered_any_session"])
        self.assertFalse(report["risk_guards"]["daily_loss_blocked_current_day"])

    def test_positive_candidate_is_withheld_when_daily_loss_guard_was_triggered(self):
        values = [12, 8] * 45
        raw = {
            "AAA": csv_for("AAA", values),
            "BBB": csv_for("BBB", values),
        }
        guarded_metrics = {
            "status": "MULTI_SYMBOL_REPLAY_COMPLETED_DIAGNOSTIC_ONLY",
            "net_return": "0.20",
            "maximum_drawdown": "0.01",
            "maximum_daily_loss": "0.08",
            "risk_guard_status": "TRIGGERED_OR_EVIDENCE_MISSING",
            "final_equity": "60.00",
            "total_fees": "0.10",
            "buy_events": 5,
            "sell_events": 5,
            "closed_trade_count_proxy": 5,
            "source_hashes": {},
            "terminal_liquidation_performed": True,
            "_score": Decimal("0.19"),
            "_net": Decimal("0.20"),
            "_drawdown": Decimal("0.01"),
            "_risk_clear": False,
        }
        with patch(
            "tools.adaptive_multi_symbol_strategy_selector_v624._replay_metrics",
            return_value=guarded_metrics,
        ):
            result = evaluate_adaptive_multi_symbol_strategy_selection_v624(
                raw_csv_by_symbol=raw, catalogue=catalogue(),
                catalogue_status=catalogue_status(),
            )
        self.assertEqual(
            result["status"],
            "SELECTION_WITHHELD_NO_DEVELOPMENT_CANDIDATE_PASSED",
        )
        self.assertEqual(result["development"]["passed_candidate_count"], 0)
        self.assertEqual(
            result["candidate_rankings"][0]["risk_guard_status"],
            "TRIGGERED_OR_EVIDENCE_MISSING",
        )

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

    def test_v622_import_runs_v624_before_purge_and_archives_only_compact_evidence(self):
        archive = MemoryArchive()
        csv_values = [12, 8] * 45

        def fetch(request, **kwargs):
            return csv_for(request["ticker"], csv_values), {
                "provider": "TWELVE_DATA",
                "exchange": "NASDAQ",
                "venue_mic": "XNAS",
                "session_evidence": {"session_completeness": "UNKNOWN"},
            }

        with tempfile.TemporaryDirectory() as directory:
            result = import_multi_symbol_bundle_v622(
                v622_request(),
                token="unit-test-key",
                budget_ledger_path=Path(directory) / "provider-budget.jsonl",
                research_archive=archive,
                now_utc=datetime(2026, 12, 10, tzinfo=timezone.utc),
                fetcher=fetch,
                strategy_replay_requested=True,
                adaptive_strategy_catalogue=catalogue(),
                adaptive_catalogue_status=catalogue_status(),
            )

        selection = result["adaptive_strategy_selection_v624"]
        self.assertEqual(
            selection["status"],
            "RESEARCH_CANDIDATE_PASSED_THREE_STAGE_OUT_OF_SAMPLE",
        )
        self.assertEqual(selection["source_csv_sha256"], result["source_csv_sha256"])
        self.assertEqual(selection["synchronized_timestamp_count"], 90)
        self.assertFalse(result["raw_ohlcv_persisted"])
        self.assertFalse(result["dataset_admitted"])
        self.assertFalse(result["strategy_approved"])
        self.assertFalse(result["paper_order_submission_enabled"])
        self.assertFalse(result["live_trading_enabled"])

        archived = archive.read(result["run_id"])["result"]
        serialized = json.dumps(archived, sort_keys=True)
        self.assertIn("adaptive_strategy_selection_v624", archived)
        self.assertNotIn("raw_csv_by_symbol", archived)
        self.assertNotIn("instrument_id,ticker", serialized)
        self.assertNotIn('"open"', serialized)
        self.assertNotIn('"close"', serialized)

        latest = build_adaptive_multi_symbol_selection_status_v624(archive)
        self.assertEqual(latest["status"], selection["status"])
        self.assertEqual(latest["latest_run_id"], result["run_id"])
        self.assertFalse(latest["dataset_admitted"])
        self.assertFalse(latest["paper_order_submission_enabled"])
        self.assertFalse(latest["live_trading_enabled"])

    def test_v622_without_reviewed_catalogue_keeps_benchmark_and_withholds_v624(self):
        archive = MemoryArchive()

        def fetch(request, **kwargs):
            return csv_for(request["ticker"], [12, 8] * 15), {
                "provider": "TWELVE_DATA",
                "exchange": "NASDAQ",
                "venue_mic": "XNAS",
                "session_evidence": {"session_completeness": "UNKNOWN"},
            }

        catalogue_receipt = {
            "schema": "STRATEGY_CATALOG_IMPORT_STATUS_V1",
            "catalogue_configured": True,
            "catalogue_status": "REVIEWED_NO_RESEARCH_CANDIDATES",
            "entries": [],
        }
        with tempfile.TemporaryDirectory() as directory:
            result = import_multi_symbol_bundle_v622(
                v622_request(),
                token="unit-test-key",
                budget_ledger_path=Path(directory) / "provider-budget.jsonl",
                research_archive=archive,
                now_utc=datetime(2026, 12, 10, tzinfo=timezone.utc),
                fetcher=fetch,
                strategy_replay_requested=True,
                adaptive_strategy_catalogue=None,
                adaptive_catalogue_status=catalogue_receipt,
            )

        selection = result["adaptive_strategy_selection_v624"]
        self.assertEqual(
            result["market_benchmark"]["status"],
            "COMPLETED_DIAGNOSTIC_REFERENCE_ONLY",
        )
        self.assertEqual(
            selection["status"],
            "SELECTION_WITHHELD_NO_APPROVED_CATALOGUE",
        )
        self.assertEqual(selection["reason"], "NO_FULLY_REVIEWED_RESEARCH_ELIGIBLE_CATALOGUE")
        self.assertFalse(result["strategy_replay"]["performed"])
        self.assertFalse(selection["strategy_approved"])
        self.assertFalse(selection["strategy_promotion_authorized"])
        self.assertFalse(selection["paper_order_submission_enabled"])
        self.assertFalse(selection["live_trading_enabled"])
        self.assertFalse(result["raw_ohlcv_persisted"])
        archived = archive.read(result["run_id"])["result"]
        self.assertNotIn("raw_csv_by_symbol", archived)
        self.assertIn("adaptive_strategy_selection_v624", archived)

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
