"""V624: reviewed-catalogue, three-stage walk-forward selection for multi-symbol research.

The selector ranks only explicitly reviewed, research-licensed catalogue entries.
It uses a development window, a later validation window, and a final untouched
holdout. It returns a provisional research leader only; it never approves,
promotes, allocates real capital, or submits broker orders.
"""
from __future__ import annotations

import csv
import hashlib
import io
from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal, InvalidOperation

from ma_engine import (
    MeanReversionStrategy,
    MomentumStrategy,
    MovingAverageCrossStrategy,
    StrategyCatalogEntry,
    StrategyLicenseStatus,
    StrategyReviewStatus,
    ThresholdStrategy,
    build_strategy_catalog,
)
from tools.twelvedata_multi_symbol_portfolio_replay_v621 import (
    FIELDS,
    replay_multi_symbol_portfolio_v621,
)

SCHEMA = "ADAPTIVE_MULTI_SYMBOL_WALK_FORWARD_SELECTION_V624"
RUN_TYPE = "TWELVE_DATA_MULTI_SYMBOL_BUNDLE_V622"
MAX_CANDIDATES = 128
_MIN_BARS_PER_PHASE = 4


def strategy_fingerprint(strategy):
    entry = StrategyCatalogEntry(
        strategy=strategy,
        origin="fingerprint-check",
        source_ref="fingerprint-check",
        license_status=StrategyLicenseStatus.CONFIRMED_RESEARCH,
        review_status=StrategyReviewStatus.ACCEPTED,
    )
    return entry.fingerprint


def _decimal(value, name):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(name + "_INVALID") from None
    if not result.is_finite():
        raise ValueError(name + "_INVALID")
    return result


def _withheld(status, *, reason, candidate_count=0, catalogue_status=None,
              symbol_count=0, total_bars=0):
    return {
        "schema": SCHEMA,
        "status": status,
        "reason": reason,
        "catalogue_status": (
            catalogue_status.get("catalogue_status")
            if isinstance(catalogue_status, dict) else "NOT_CONFIGURED"
        ),
        "eligible_candidate_count": candidate_count,
        "evaluated_candidate_count": 0,
        "symbols": [],
        "symbol_count": symbol_count,
        "synchronized_timestamp_count": total_bars,
        "development": None,
        "validation": None,
        "final_holdout": None,
        "provisional_research_leader": None,
        "candidate_rankings": [],
        "source_authenticity": "UNKNOWN",
        "data_rights": "UNKNOWN",
        "corporate_action_completeness": "UNKNOWN",
        "dataset_admitted": False,
        "strategy_approved": False,
        "strategy_promotion_authorized": False,
        "automatic_strategy_promotion": False,
        "paper_order_submission_enabled": False,
        "live_trading_enabled": False,
        "broker_contacted": False,
    }


def materialize_reviewed_strategy_catalogue_v624(catalogue_status):
    """Rebuild only fully reviewed, explicitly research-eligible imported entries."""
    if not isinstance(catalogue_status, dict):
        return None
    if (catalogue_status.get("schema") != "STRATEGY_CATALOG_IMPORT_STATUS_V1"
            or catalogue_status.get("catalogue_configured") is not True):
        return None
    rows = catalogue_status.get("entries")
    if not isinstance(rows, list):
        return None

    materialized = []
    for row in rows:
        if not isinstance(row, dict) or row.get("eligible_for_research") is not True:
            continue
        if (row.get("review_status") != "ACCEPTED"
                or row.get("source_reviewed") is not True
                or row.get("license_evidence_reviewed") is not True
                or row.get("license_status") not in {"CONFIRMED_RESEARCH", "CONFIRMED_OPEN"}):
            continue
        strategy_id = row.get("strategy_id")
        parameters = row.get("parameters")
        if not isinstance(strategy_id, str) or not strategy_id.strip() or not isinstance(parameters, dict):
            raise ValueError("CATALOGUE_ELIGIBLE_ENTRY_INVALID")
        implementation = row.get("implementation")
        if implementation == "ThresholdStrategy":
            if set(parameters) != {"threshold"}:
                raise ValueError("CATALOGUE_PARAMETERS_INVALID")
            strategy = ThresholdStrategy(strategy_id, _decimal(parameters["threshold"], "THRESHOLD"))
        elif implementation == "MovingAverageCrossStrategy":
            if set(parameters) != {"short_window", "long_window"}:
                raise ValueError("CATALOGUE_PARAMETERS_INVALID")
            strategy = MovingAverageCrossStrategy(
                strategy_id, parameters["short_window"], parameters["long_window"],
            )
        elif implementation == "MomentumStrategy":
            if set(parameters) != {"lookback", "entry_threshold"}:
                raise ValueError("CATALOGUE_PARAMETERS_INVALID")
            strategy = MomentumStrategy(
                strategy_id, parameters["lookback"],
                _decimal(parameters["entry_threshold"], "ENTRY_THRESHOLD"),
            )
        elif implementation == "MeanReversionStrategy":
            if set(parameters) != {"lookback", "entry_deviation"}:
                raise ValueError("CATALOGUE_PARAMETERS_INVALID")
            strategy = MeanReversionStrategy(
                strategy_id, parameters["lookback"],
                _decimal(parameters["entry_deviation"], "ENTRY_DEVIATION"),
            )
        else:
            continue
        if (row.get("definition_sha256") != strategy_fingerprint(strategy)
                or not isinstance(row.get("origin"), str) or not row["origin"].strip()
                or not isinstance(row.get("source_ref"), str) or not row["source_ref"].strip()):
            return None
        materialized.append(StrategyCatalogEntry(
            strategy=strategy,
            origin=row["origin"],
            source_ref=row["source_ref"],
            license_status=StrategyLicenseStatus(row["license_status"]),
            review_status=StrategyReviewStatus.ACCEPTED,
        ))
    if not materialized:
        return None
    if len(materialized) > MAX_CANDIDATES:
        raise ValueError("CATALOGUE_CANDIDATE_LIMIT_EXCEEDED")
    return build_strategy_catalog(materialized)


def _parse_bundle(raw_csv_by_symbol, expected_hashes):
    if not isinstance(raw_csv_by_symbol, Mapping) or not 2 <= len(raw_csv_by_symbol) <= 5:
        raise ValueError("SYMBOL_UNIVERSE_INVALID")
    symbols = sorted(raw_csv_by_symbol)
    rows_by_symbol = {}
    timestamp_grid = None
    full_hashes = {}
    for symbol in symbols:
        raw = raw_csv_by_symbol[symbol]
        if not isinstance(symbol, str) or not symbol or not isinstance(raw, bytes) or not raw:
            raise ValueError("RAW_BUNDLE_INPUT_INVALID")
        digest = hashlib.sha256(raw).hexdigest()
        full_hashes[symbol] = digest
        if isinstance(expected_hashes, dict) and expected_hashes.get(symbol) != digest:
            raise ValueError("SOURCE_HASH_MISMATCH")
        try:
            reader = csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""))
            if tuple(reader.fieldnames or ()) != tuple(FIELDS):
                raise ValueError("CSV_HEADER_MISMATCH")
            rows = list(reader)
        except (UnicodeError, csv.Error):
            raise ValueError("CSV_DECODE_FAILED") from None
        if len(rows) < 12 or len(rows) > 5000:
            raise ValueError("TEMPORAL_DEPTH_INVALID")
        stamps = []
        for row in rows:
            if None in row or any(row.get(key) is None for key in FIELDS):
                raise ValueError("CSV_ROW_INVALID")
            try:
                parsed = datetime.fromisoformat(row["timestamp_utc"].replace("Z", "+00:00"))
            except (TypeError, ValueError):
                raise ValueError("TIMESTAMP_INVALID") from None
            if parsed.tzinfo is None or parsed.utcoffset() is None or parsed.microsecond:
                raise ValueError("TIMESTAMP_INVALID")
            if int(parsed.timestamp()) % 300:
                raise ValueError("TIMESTAMP_NOT_ALIGNED_TO_5M")
            stamps.append(parsed)
        if stamps != sorted(set(stamps)):
            raise ValueError("TIMESTAMPS_NOT_UNIQUE_CHRONOLOGICAL")
        current_grid = tuple(stamps)
        if timestamp_grid is None:
            timestamp_grid = current_grid
        elif current_grid != timestamp_grid:
            raise ValueError("SYNCHRONIZED_TIMESTAMP_GRID_REQUIRED")
        rows_by_symbol[symbol] = rows
    return symbols, rows_by_symbol, timestamp_grid, full_hashes


def _csv_window(rows, start, end):
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows[start:end])
    return buffer.getvalue().encode("utf-8")


def _minimum_history(strategy):
    kind = type(strategy).__name__
    if kind == "ThresholdStrategy":
        return 1
    if kind == "MovingAverageCrossStrategy":
        return strategy.long_window + 1
    if kind in {"MomentumStrategy", "MeanReversionStrategy"}:
        return strategy.lookback + 1
    return 10**9


def _replay_metrics(raw_window, catalogue, strategy_id, symbols, *,
                    initial_cash, max_drawdown, fee_rate, slippage_rate):
    assignments = {symbol: strategy_id for symbol in symbols}
    report = replay_multi_symbol_portfolio_v621(
        raw_window,
        catalogue=catalogue,
        strategy_ids_by_symbol=assignments,
        initial_cash=str(initial_cash),
        max_gross_exposure="0.80",
        max_position_exposure="0.50",
        max_order_notional="0.25",
        max_drawdown=str(max_drawdown),
        max_daily_loss="0.05",
        fee_rate=str(fee_rate),
        slippage_rate=str(slippage_rate),
        terminal_liquidation=True,
    )
    buys = sum(event.get("side") == "BUY" for event in report.get("events", []))
    sells = sum(event.get("side") == "SELL" for event in report.get("events", []))
    closed = min(buys, sells)
    net_return = _decimal(report.get("net_return"), "NET_RETURN")
    drawdown = _decimal(report.get("maximum_drawdown"), "MAXIMUM_DRAWDOWN")

    # A positive ending return is not enough if the path hit a portfolio guard.
    # V621 records daily loss per bar and guard-trigger constraints; require both
    # forms of evidence so a recovered intraday loss cannot silently pass.
    curve = report.get("equity_curve")
    daily_losses = []
    evidence_complete = isinstance(curve, list) and bool(curve)
    if evidence_complete:
        for point in curve:
            if not isinstance(point, dict) or point.get("daily_loss") is None:
                evidence_complete = False
                break
            daily_losses.append(_decimal(point["daily_loss"], "DAILY_LOSS"))
    maximum_daily_loss = max(daily_losses) if evidence_complete else None
    guards = report.get("risk_guards")
    constraints = report.get("constraints")
    if (not isinstance(guards, dict)
            or type(guards.get("daily_loss_blocked_current_day")) is not bool
            or type(guards.get("daily_loss_guard_triggered_any_session")) is not bool
            or type(guards.get("max_drawdown_blocked_remainder_of_replay")) is not bool
            or not isinstance(constraints, list)):
        evidence_complete = False
    guard_reasons = {
        row.get("reason") for row in constraints
        if isinstance(row, dict)
    } if isinstance(constraints, list) else set()
    risk_guard_clear = (
        evidence_complete
        and guards["daily_loss_blocked_current_day"] is False
        and guards["daily_loss_guard_triggered_any_session"] is False
        and guards["max_drawdown_blocked_remainder_of_replay"] is False
        and not ({"DAILY_LOSS_GUARD", "MAX_DRAWDOWN_GUARD"} & guard_reasons)
        and maximum_daily_loss < Decimal("0.05")
        and drawdown < _decimal(max_drawdown, "MAX_DRAWDOWN")
    )
    return {
        "status": report.get("status"),
        "net_return": str(net_return),
        "maximum_drawdown": str(drawdown),
        "maximum_daily_loss": str(maximum_daily_loss) if maximum_daily_loss is not None else None,
        "risk_guard_status": "CLEAR" if risk_guard_clear else "TRIGGERED_OR_EVIDENCE_MISSING",
        "final_equity": report.get("final_equity"),
        "total_fees": report.get("total_fees"),
        "buy_events": buys,
        "sell_events": sells,
        "closed_trade_count_proxy": closed,
        "source_hashes": report.get("source_hashes"),
        "terminal_liquidation_performed": report.get("terminal_liquidation_performed") is True,
        "_score": net_return - drawdown,
        "_net": net_return,
        "_drawdown": drawdown,
        "_risk_clear": risk_guard_clear,
    }


def _public_metrics(metrics):
    return {key: value for key, value in metrics.items() if not key.startswith("_")}


def _benchmark_holdout(rows_by_symbol, symbols, *, initial_cash, fee_rate, slippage_rate):
    initial = _decimal(initial_cash, "INITIAL_CASH")
    fee = _decimal(fee_rate, "FEE_RATE")
    slip = _decimal(slippage_rate, "SLIPPAGE_RATE")
    if initial <= 0 or not 0 <= fee < 1 or not 0 <= slip < 1:
        raise ValueError("BENCHMARK_COSTS_INVALID")
    target = min(
        initial * Decimal("0.25"),
        initial * Decimal("0.80") / Decimal(len(symbols)),
        initial * Decimal("0.50"),
    )
    cash = initial
    positions = {}
    for symbol in symbols:
        opening = _decimal(rows_by_symbol[symbol][0]["open"], "OPEN")
        fill = opening * (Decimal(1) + slip)
        quantity = target / (fill * (Decimal(1) + fee))
        notional = quantity * fill
        commission = notional * fee
        cash -= notional + commission
        positions[symbol] = quantity
    peak, max_dd = initial, Decimal(0)
    for index in range(len(rows_by_symbol[symbols[0]])):
        market_value = sum(
            positions[symbol] * _decimal(rows_by_symbol[symbol][index]["close"], "CLOSE")
            for symbol in symbols
        )
        equity = cash + market_value
        peak = max(peak, equity)
        max_dd = max(max_dd, max(Decimal(0), (peak - equity) / peak))
    proceeds = Decimal(0)
    for symbol in symbols:
        close = _decimal(rows_by_symbol[symbol][-1]["close"], "CLOSE")
        gross = positions[symbol] * close * (Decimal(1) - slip)
        proceeds += gross - gross * fee
    final = cash + proceeds
    max_dd = max(max_dd, max(Decimal(0), (peak - final) / peak))
    return {
        "benchmark_type": "EQUAL_WEIGHT_LONG_ONLY_BUY_AND_HOLD",
        "initial_cash": str(initial),
        "final_equity": str(final),
        "net_return": str((final - initial) / initial),
        "maximum_drawdown": str(max_dd),
        "fee_per_side": str(fee),
        "slippage_per_side": str(slip),
        "terminal_liquidation_performed": True,
        "strategy_used": False,
    }


def evaluate_adaptive_multi_symbol_strategy_selection_v624(
    *, raw_csv_by_symbol, catalogue, catalogue_status=None, source_csv_sha256=None,
    initial_cash="50.00", max_drawdown="0.10", fee_rate="0.001", slippage_rate="0.001",
):
    """Select on the first 60%, confirm on 20%, and score once on final 20%."""
    if catalogue is None:
        return _withheld(
            "SELECTION_WITHHELD_NO_APPROVED_CATALOGUE",
            reason="NO_FULLY_REVIEWED_RESEARCH_ELIGIBLE_CATALOGUE",
            catalogue_status=catalogue_status,
        )
    entries = getattr(catalogue, "entries", None)
    if not isinstance(entries, tuple):
        return _withheld(
            "SELECTION_WITHHELD_CATALOGUE_INVALID",
            reason="CATALOGUE_ENTRIES_INVALID",
            catalogue_status=catalogue_status,
        )
    eligible = [entry for entry in entries if getattr(entry, "eligible_for_research", False)]
    eligible.sort(key=lambda entry: entry.strategy_id)
    if not eligible:
        return _withheld(
            "SELECTION_WITHHELD_NO_APPROVED_CATALOGUE",
            reason="NO_RESEARCH_ELIGIBLE_ENTRIES",
            catalogue_status=catalogue_status,
        )
    if len(eligible) > MAX_CANDIDATES:
        return _withheld(
            "SELECTION_WITHHELD_CATALOGUE_TOO_LARGE",
            reason="CATALOGUE_CANDIDATE_LIMIT_EXCEEDED",
            candidate_count=len(eligible),
            catalogue_status=catalogue_status,
        )
    try:
        symbols, rows_by_symbol, timestamps, hashes = _parse_bundle(
            raw_csv_by_symbol, source_csv_sha256,
        )
    except ValueError as exc:
        return _withheld(
            "SELECTION_WITHHELD_INVALID_DATA",
            reason=str(exc)[:120],
            candidate_count=len(eligible),
            catalogue_status=catalogue_status,
        )

    count = len(timestamps)
    dev_end, validation_end = int(count * 0.60), int(count * 0.80)
    if min(dev_end, validation_end - dev_end, count - validation_end) < _MIN_BARS_PER_PHASE:
        return _withheld(
            "SELECTION_WITHHELD_INSUFFICIENT_TEMPORAL_DEPTH",
            reason="THREE_CHRONOLOGICAL_PHASES_REQUIRE_AT_LEAST_FOUR_BARS_EACH",
            candidate_count=len(eligible),
            catalogue_status=catalogue_status,
            symbol_count=len(symbols),
            total_bars=count,
        )

    phase_bounds = {
        "development": (0, dev_end),
        "validation": (dev_end, validation_end),
        "final_holdout": (validation_end, count),
    }
    eligible_depth = [
        entry for entry in eligible
        if all((end - start) >= max(_MIN_BARS_PER_PHASE, _minimum_history(entry.strategy) + 2)
               for start, end in phase_bounds.values())
    ]
    if not eligible_depth:
        return _withheld(
            "SELECTION_WITHHELD_INSUFFICIENT_STRATEGY_HISTORY",
            reason="NO_CANDIDATE_FITS_ALL_THREE_TIME_WINDOWS",
            candidate_count=len(eligible),
            catalogue_status=catalogue_status,
            symbol_count=len(symbols),
            total_bars=count,
        )
    if len(eligible_depth) > MAX_CANDIDATES:
        return _withheld(
            "SELECTION_WITHHELD_CATALOGUE_TOO_LARGE",
            reason="CATALOGUE_CANDIDATE_LIMIT_EXCEEDED",
            candidate_count=len(eligible_depth),
            catalogue_status=catalogue_status,
            symbol_count=len(symbols),
            total_bars=count,
        )

    windows = {}
    for phase, (start, end) in phase_bounds.items():
        windows[phase] = {
            symbol: _csv_window(rows_by_symbol[symbol], start, end)
            for symbol in symbols
        }

    development_rows = []
    risk_limit = _decimal(max_drawdown, "MAX_DRAWDOWN")
    for entry in eligible_depth:
        try:
            metrics = _replay_metrics(
                windows["development"], catalogue, entry.strategy_id, symbols,
                initial_cash=initial_cash, max_drawdown=risk_limit,
                fee_rate=fee_rate, slippage_rate=slippage_rate,
            )
            passed = (
                metrics["_net"] > 0
                and metrics["_drawdown"] < risk_limit
                and metrics["_risk_clear"]
                and metrics["closed_trade_count_proxy"] >= 2
            )
            development_rows.append({
                "strategy_id": entry.strategy_id,
                "implementation": entry.implementation,
                "passed_development_gate": passed,
                **_public_metrics(metrics),
                "_score": metrics["_score"],
                "_net": metrics["_net"],
                "_drawdown": metrics["_drawdown"],
            })
        except ValueError as exc:
            development_rows.append({
                "strategy_id": entry.strategy_id,
                "implementation": entry.implementation,
                "passed_development_gate": False,
                "withheld_reason": str(exc)[:120],
                "_score": Decimal("-Infinity"),
                "_net": Decimal("-Infinity"),
                "_drawdown": Decimal("Infinity"),
            })

    passed = [row for row in development_rows if row["passed_development_gate"]]
    passed.sort(key=lambda row: (-row["_score"], -row["_net"], row["_drawdown"], row["strategy_id"]))
    rankings = [
        {key: value for key, value in row.items() if not key.startswith("_")}
        for row in sorted(development_rows, key=lambda row: (
            -row["_score"], -row["_net"], row["_drawdown"], row["strategy_id"],
        ))
    ]
    if not passed:
        return {
            **_withheld(
                "SELECTION_WITHHELD_NO_DEVELOPMENT_CANDIDATE_PASSED",
                reason="NO_CANDIDATE_MET_RETURN_DRAWDOWN_RISK_GUARD_AND_MINIMUM_TRADE_GATES",
                candidate_count=len(eligible),
                catalogue_status=catalogue_status,
                symbol_count=len(symbols),
                total_bars=count,
            ),
            "symbols": symbols,
            "source_csv_sha256": hashes,
            "development": {
                "bar_count": dev_end,
                "start_timestamp": timestamps[0].isoformat(),
                "end_timestamp": timestamps[dev_end - 1].isoformat(),
                "passed_candidate_count": 0,
            },
            "candidate_rankings": rankings,
        }

    leader_id = passed[0]["strategy_id"]
    leader_entry = next(entry for entry in eligible_depth if entry.strategy_id == leader_id)
    validation = _replay_metrics(
        windows["validation"], catalogue, leader_id, symbols,
        initial_cash=initial_cash, max_drawdown=risk_limit,
        fee_rate=fee_rate, slippage_rate=slippage_rate,
    )
    validation_passed = (
        validation["_net"] > 0
        and validation["_drawdown"] < risk_limit
        and validation["_risk_clear"]
        and validation["closed_trade_count_proxy"] >= 1
    )
    if not validation_passed:
        return {
            **_withheld(
                "SELECTION_WITHHELD_WALK_FORWARD_VALIDATION_FAILED",
                reason="DEVELOPMENT_LEADER_FAILED_LATER_VALIDATION_WINDOW",
                candidate_count=len(eligible),
                catalogue_status=catalogue_status,
                symbol_count=len(symbols),
                total_bars=count,
            ),
            "symbols": symbols,
            "source_csv_sha256": hashes,
            "development": {
                "bar_count": dev_end,
                "start_timestamp": timestamps[0].isoformat(),
                "end_timestamp": timestamps[dev_end - 1].isoformat(),
                "passed_candidate_count": len(passed),
                "leader": {
                    "strategy_id": leader_id,
                    "implementation": leader_entry.implementation,
                    **_public_metrics(passed[0]),
                },
            },
            "validation": {
                "bar_count": validation_end - dev_end,
                "start_timestamp": timestamps[dev_end].isoformat(),
                "end_timestamp": timestamps[validation_end - 1].isoformat(),
                "passed": False,
                **_public_metrics(validation),
            },
            "candidate_rankings": rankings,
        }

    holdout = _replay_metrics(
        windows["final_holdout"], catalogue, leader_id, symbols,
        initial_cash=initial_cash, max_drawdown=risk_limit,
        fee_rate=fee_rate, slippage_rate=slippage_rate,
    )
    benchmark_rows = {
        symbol: rows_by_symbol[symbol][validation_end:count]
        for symbol in symbols
    }
    benchmark = _benchmark_holdout(
        benchmark_rows, symbols, initial_cash=initial_cash,
        fee_rate=fee_rate, slippage_rate=slippage_rate,
    )
    benchmark_net = _decimal(benchmark["net_return"], "BENCHMARK_RETURN")
    holdout_passed = (
        holdout["_net"] > 0
        and holdout["_drawdown"] < risk_limit
        and holdout["_risk_clear"]
        and holdout["closed_trade_count_proxy"] >= 1
        and holdout["_net"] > benchmark_net
    )
    final_holdout = {
        "bar_count": count - validation_end,
        "start_timestamp": timestamps[validation_end].isoformat(),
        "end_timestamp": timestamps[-1].isoformat(),
        "passed": holdout_passed,
        "strategy": _public_metrics(holdout),
        "matched_market_benchmark": benchmark,
        "strategy_minus_benchmark_net_return": str(holdout["_net"] - benchmark_net),
        "turnover": "UNKNOWN_NOT_RELIABLY_MEASURED",
    }
    if not holdout_passed:
        return {
            **_withheld(
                "SELECTION_WITHHELD_FINAL_HOLDOUT_GATE_FAILED",
                reason="FINAL_UNTOUCHED_HOLDOUT_DID_NOT_BEAT_MATCHED_BENCHMARK_OR_BREACHES_RISK_GATES",
                candidate_count=len(eligible),
                catalogue_status=catalogue_status,
                symbol_count=len(symbols),
                total_bars=count,
            ),
            "symbols": symbols,
            "source_csv_sha256": hashes,
            "development": {
                "bar_count": dev_end,
                "start_timestamp": timestamps[0].isoformat(),
                "end_timestamp": timestamps[dev_end - 1].isoformat(),
                "passed_candidate_count": len(passed),
                "leader": {
                    "strategy_id": leader_id,
                    "implementation": leader_entry.implementation,
                    **_public_metrics(passed[0]),
                },
            },
            "validation": {
                "bar_count": validation_end - dev_end,
                "start_timestamp": timestamps[dev_end].isoformat(),
                "end_timestamp": timestamps[validation_end - 1].isoformat(),
                "passed": True,
                **_public_metrics(validation),
            },
            "final_holdout": final_holdout,
            "candidate_rankings": rankings,
        }

    return {
        "schema": SCHEMA,
        "status": "RESEARCH_CANDIDATE_PASSED_THREE_STAGE_OUT_OF_SAMPLE",
        "reason": "PROVISIONAL_RESEARCH_LEADER_ONLY_NOT_APPROVED_OR_PROMOTED",
        "catalogue_status": (
            catalogue_status.get("catalogue_status")
            if isinstance(catalogue_status, dict) else "REVIEWED_CATALOGUE"
        ),
        "catalogue_sha256": getattr(catalogue, "catalogue_sha256", None),
        "eligible_candidate_count": len(eligible),
        "evaluated_candidate_count": len(eligible_depth),
        "symbols": symbols,
        "symbol_count": len(symbols),
        "synchronized_timestamp_count": count,
        "source_csv_sha256": hashes,
        "development": {
            "bar_count": dev_end,
            "start_timestamp": timestamps[0].isoformat(),
            "end_timestamp": timestamps[dev_end - 1].isoformat(),
            "passed_candidate_count": len(passed),
            "leader": {
                "strategy_id": leader_id,
                "implementation": leader_entry.implementation,
                **_public_metrics(passed[0]),
            },
        },
        "validation": {
            "bar_count": validation_end - dev_end,
            "start_timestamp": timestamps[dev_end].isoformat(),
            "end_timestamp": timestamps[validation_end - 1].isoformat(),
            "passed": True,
            **_public_metrics(validation),
        },
        "final_holdout": final_holdout,
        "provisional_research_leader": {
            "strategy_id": leader_id,
            "implementation": leader_entry.implementation,
            "eligible_for_promotion": False,
            "eligible_for_paper": False,
            "eligible_for_live": False,
        },
        "candidate_rankings": rankings,
        "selection_method": {
            "development_fraction": "0.60",
            "validation_fraction": "0.20",
            "untouched_final_holdout_fraction": "0.20",
            "ranking_score": "NET_RETURN_MINUS_MAXIMUM_DRAWDOWN",
            "minimum_development_closed_trades": 2,
            "minimum_validation_closed_trades": 1,
            "minimum_final_holdout_closed_trades": 1,
            "same_fees_and_slippage_across_phases": True,
            "signal_fill_policy": "COMPLETED_CLOSE_THEN_NEXT_BAR_OPEN",
        },
        "source_authenticity": "UNKNOWN",
        "data_rights": "UNKNOWN",
        "corporate_action_completeness": "UNKNOWN",
        "dataset_admitted": False,
        "strategy_approved": False,
        "strategy_promotion_authorized": False,
        "automatic_strategy_promotion": False,
        "paper_order_submission_enabled": False,
        "live_trading_enabled": False,
        "broker_contacted": False,
    }


def build_adaptive_multi_symbol_selection_status_v624(research_archive):
    """Read the most recent archived V622 cycle's V624 selection summary."""
    base = {
        "schema": "ADAPTIVE_MULTI_SYMBOL_SELECTION_STATUS_V624",
        "status": "NO_ARCHIVED_MULTI_SYMBOL_BUNDLE",
        "latest_run_id": None,
        "adaptive_selection": None,
        "dataset_admitted": False,
        "paper_order_submission_enabled": False,
        "live_trading_enabled": False,
    }
    if research_archive is None:
        return {**base, "status": "RESEARCH_ARCHIVE_UNAVAILABLE"}
    runs = [
        row for row in research_archive.list_runs(500)
        if row.get("run_type") == RUN_TYPE
    ]
    if not runs:
        return base
    latest = max(runs, key=lambda row: (
        str(row.get("archived_at", "")), str(row.get("run_id", "")),
    ))
    record = research_archive.read(latest["run_id"])
    result = record.get("result") if isinstance(record, dict) else None
    if not isinstance(result, dict):
        return {**base, "status": "LATEST_ARCHIVE_RECORD_INVALID"}
    selection = result.get("adaptive_strategy_selection_v624")
    if not isinstance(selection, dict) or selection.get("schema") != SCHEMA:
        return {
            **base,
            "status": "LATEST_BUNDLE_HAS_NO_V624_SELECTION",
            "latest_run_id": latest["run_id"],
        }
    return {
        **base,
        "status": selection.get("status", "SELECTION_STATUS_UNKNOWN"),
        "latest_run_id": latest["run_id"],
        "adaptive_selection": selection,
        "dataset_admitted": False,
    }
