from __future__ import annotations

import shutil
import sys
from pathlib import Path


def replace_exact(path: Path, old: str, new: str, expected: int = 1) -> None:
    source = path.read_text(encoding="utf-8")
    actual = source.count(old)
    if actual != expected:
        raise SystemExit(f"V624_PATCH_ANCHOR_MISMATCH:{path.name}:{actual}:{expected}")
    path.write_text(source.replace(old, new), encoding="utf-8", newline="")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: apply_v624_adaptive_selector.py PRIVATE_SOURCE_ROOT")
    root = Path(sys.argv[1]).resolve()
    if not root.is_dir():
        raise SystemExit("PRIVATE_SOURCE_ROOT_NOT_FOUND")
    overlay = Path(__file__).resolve().parent / "files"

    source_module = overlay / "tools" / "adaptive_multi_symbol_strategy_selector_v624.py"
    source_test = overlay / "tests" / "test_adaptive_multi_symbol_strategy_selector_v624.py"
    (root / "tools").mkdir(parents=True, exist_ok=True)
    (root / "tests").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source_module, root / "tools" / source_module.name)
    shutil.copyfile(source_test, root / "tests" / source_test.name)

    v621 = root / "tools" / "twelvedata_multi_symbol_portfolio_replay_v621.py"
    replace_exact(
        v621,
        '    daily_blocked = False\n'
        '    drawdown_blocked = False',
        '    daily_blocked = False\n'
        '    daily_loss_guard_triggered_any_session = False\n'
        '    drawdown_blocked = False',
    )
    for old_gate in (
        '        if open_daily_loss >= daily_cap:\n'
        '            daily_blocked = True',
        '            if current_daily_loss >= daily_cap:\n'
        '                daily_blocked = True',
        '        if daily_loss >= daily_cap:\n'
        '            daily_blocked = True',
    ):
        new_gate = old_gate + '\n' + (
            '                daily_loss_guard_triggered_any_session = True'
            if old_gate.startswith('            if current_daily_loss')
            else '            daily_loss_guard_triggered_any_session = True'
        )
        replace_exact(v621, old_gate, new_gate)
    replace_exact(
        v621,
        '            "daily_loss_blocked_current_day": daily_blocked,\n'
        '            "max_drawdown_blocked_remainder_of_replay": drawdown_blocked,',
        '            "daily_loss_blocked_current_day": daily_blocked,\n'
        '            "daily_loss_guard_triggered_any_session": daily_loss_guard_triggered_any_session,\n'
        '            "max_drawdown_blocked_remainder_of_replay": drawdown_blocked,',
    )

    v622 = root / "tools" / "twelvedata_multi_symbol_bundle_v622.py"
    replace_exact(
        v622,
        "    fetcher=None, strategy_catalogue=None, strategy_ids_by_symbol=None,\n"
        "    lifecycle_by_strategy=None, strategy_replay_requested=False,\n"
        "):",
        "    fetcher=None, strategy_catalogue=None, strategy_ids_by_symbol=None,\n"
        "    lifecycle_by_strategy=None, strategy_replay_requested=False,\n"
        "    adaptive_strategy_catalogue=None, adaptive_catalogue_status=None,\n"
        "):",
    )
    replace_exact(
        v622,
        "    raw_csv_by_symbol.clear()\n"
        "    raw_csv_by_symbol = None\n"
        "    replay_status = (",
        "    from tools.adaptive_multi_symbol_strategy_selector_v624 import (\n"
        "        evaluate_adaptive_multi_symbol_strategy_selection_v624,\n"
        "    )\n"
        "    adaptive_selection = evaluate_adaptive_multi_symbol_strategy_selection_v624(\n"
        "        raw_csv_by_symbol=raw_csv_by_symbol,\n"
        "        catalogue=adaptive_strategy_catalogue,\n"
        "        catalogue_status=adaptive_catalogue_status,\n"
        "        source_csv_sha256=hashes,\n"
        "        initial_cash=\"50.00\", max_drawdown=\"0.10\",\n"
        "        fee_rate=\"0.001\", slippage_rate=\"0.001\",\n"
        "    )\n"
        "    raw_csv_by_symbol.clear()\n"
        "    raw_csv_by_symbol = None\n"
        "    replay_status = (",
    )
    replace_exact(
        v622,
        '        "strategy_replay": strategy_replay,\n'
        '        "benchmark_vs_strategy_comparison": comparison,',
        '        "strategy_replay": strategy_replay,\n'
        '        "adaptive_strategy_selection_v624": adaptive_selection,\n'
        '        "benchmark_vs_strategy_comparison": comparison,',
    )

    dashboard = root / "apps" / "research-command-center" / "strategy-intelligence.html"
    replace_exact(
        dashboard,
        '</header>\n<details class="ma-details"><summary>Offline synthetic diagnostics · optional</summary>',
        '</header>\n'
        '<section class="panel" id="v624-adaptive-panel" aria-live="polite">\n'
        ' <div class="section-head"><h2>V624 · Adaptive multi-symbol selection</h2><span class="pill">ARCHIVE-DERIVED · READ ONLY</span></div>\n'
        ' <p class="muted">The latest multi-symbol cycle is checked automatically. Only reviewed, research-licensed candidates can enter the three-stage walk-forward review.</p>\n'
        ' <div class="stats" aria-label="V624 selection summary">\n'
        '  <article class="stat"><b id="v624-state">—</b><span>Selection state</span></article>\n'
        '  <article class="stat"><b id="v624-eligible">—</b><span>Eligible candidates</span></article>\n'
        '  <article class="stat"><b id="v624-holdout">—</b><span>Final holdout return</span></article>\n'
        '  <article class="stat"><b id="v624-benchmark">—</b><span>Matched benchmark return</span></article>\n'
        ' </div>\n'
        ' <div id="v624-result" class="candidate" style="margin-top:14px">Checking the latest archived multi-symbol cycle…</div>\n'
        ' <div class="notice">The final holdout is kept separate from candidate ranking. A pass is a provisional research result only: it does not admit data, approve or promote a strategy, or enable Paper / Live trading.</div>\n'
        ' <div id="v624-status" class="status" role="status" aria-live="polite"></div>\n'
        '</section>\n'
        '<details class="ma-details"><summary>Offline synthetic diagnostics · optional</summary>',
    )
    replace_exact(
        dashboard,
        '$("refresh").addEventListener("click",refresh);refresh();refreshV596();refreshV597();',
        'const pctV624=value=>{const n=Number(value);return Number.isFinite(n)?(n*100).toFixed(2)+"%":"—";};\n'
        'async function refreshV624(){\n'
        ' const status=$("v624-status");\n'
        ' try{\n'
        '  const response=await fetch("/api/adaptive-multi-symbol-selection-v624",{cache:"no-store"});\n'
        '  const data=await response.json();\n'
        '  if(!response.ok)throw new Error(data.error||("Request failed: "+response.status));\n'
        '  const selection=data.adaptive_selection;\n'
        '  if(!selection){\n'
        '   $("v624-state").textContent="Awaiting cycle";$("v624-eligible").textContent="—";\n'
        '   $("v624-holdout").textContent="—";$("v624-benchmark").textContent="—";\n'
        '   $("v624-result").textContent=data.status==="NO_ARCHIVED_MULTI_SYMBOL_BUNDLE"?"No multi-symbol import has been archived yet.":"The latest archive does not yet contain a V624 selection report.";\n'
        '   status.textContent="Read-only archive check · "+String(data.status||"STATUS_UNKNOWN");return;\n'
        '  }\n'
        '  const passed=selection.status==="RESEARCH_CANDIDATE_PASSED_THREE_STAGE_OUT_OF_SAMPLE";\n'
        '  const leader=selection.provisional_research_leader;const holdout=selection.final_holdout;\n'
        '  $("v624-state").textContent=passed?"Provisional pass":"Withheld";\n'
        '  $("v624-eligible").textContent=String(selection.eligible_candidate_count??0);\n'
        '  $("v624-holdout").textContent=pctV624(holdout&&holdout.strategy&&holdout.strategy.net_return);\n'
        '  $("v624-benchmark").textContent=pctV624(holdout&&holdout.matched_market_benchmark&&holdout.matched_market_benchmark.net_return);\n'
        '  $("v624-result").textContent=leader?("Provisional research leader: "+leader.strategy_id+" · "+leader.implementation+". Development and validation passed; final holdout was compared with the matched market benchmark. This is not an approval or trading signal."):(selection.reason||"No candidate passed all required evidence gates.");\n'
        '  status.textContent=String(selection.status||"SELECTION_STATUS_UNKNOWN")+" · "+String(selection.symbol_count||0)+" synchronized symbols · "+String(selection.synchronized_timestamp_count||0)+" aligned timestamps";\n'
        ' }catch(error){status.textContent="V624 summary unavailable: "+String(error.message||error).slice(0,140);}\n'
        '}\n'
        '$("refresh").addEventListener("click",refresh);refresh();refreshV596();refreshV597();refreshV624();',
    )
    server = root / "tools" / "local_server.py"
    replace_exact(
        server,
        '"/api/multi-symbol-portfolio-readiness-v621", "/api/research-cycle/archive"',
        '"/api/multi-symbol-portfolio-readiness-v621", "/api/adaptive-multi-symbol-selection-v624", "/api/research-cycle/archive"',
    )
    replace_exact(
        server,
        '                    elif request_path == "/api/multi-symbol-portfolio-readiness-v621":\n'
        '                        from tools.twelvedata_multi_symbol_portfolio_replay_v621 import (\n'
        '                            build_multi_symbol_portfolio_readiness_v621,\n'
        '                        )\n'
        '                        payload = build_multi_symbol_portfolio_readiness_v621(research_archive)\n',
        '                    elif request_path == "/api/multi-symbol-portfolio-readiness-v621":\n'
        '                        from tools.twelvedata_multi_symbol_portfolio_replay_v621 import (\n'
        '                            build_multi_symbol_portfolio_readiness_v621,\n'
        '                        )\n'
        '                        payload = build_multi_symbol_portfolio_readiness_v621(research_archive)\n'
        '                    elif request_path == "/api/adaptive-multi-symbol-selection-v624":\n'
        '                        from tools.adaptive_multi_symbol_strategy_selector_v624 import (\n'
        '                            build_adaptive_multi_symbol_selection_status_v624,\n'
        '                        )\n'
        '                        payload = build_adaptive_multi_symbol_selection_status_v624(research_archive)\n',
    )
    replace_exact(
        server,
        '                        budget_path = (\n'
        '                            Path(intraday_market_data_intake.directory)\n'
        '                            / "provider-controls" / "twelvedata-provider-requests.jsonl"\n'
        '                        )\n'
        '                        with TWELVE_DATA_IMPORT_LOCK_V608:',
        '                        budget_path = (\n'
        '                            Path(intraday_market_data_intake.directory)\n'
        '                            / "provider-controls" / "twelvedata-provider-requests.jsonl"\n'
        '                        )\n'
        '                        from tools.strategy_catalog_import_service_v1 import (\n'
        '                            build_strategy_catalog_import_status_v1,\n'
        '                        )\n'
        '                        from tools.adaptive_multi_symbol_strategy_selector_v624 import (\n'
        '                            materialize_reviewed_strategy_catalogue_v624,\n'
        '                        )\n'
        '                        catalogue_status = build_strategy_catalog_import_status_v1(research_archive)\n'
        '                        adaptive_catalogue = materialize_reviewed_strategy_catalogue_v624(catalogue_status)\n'
        '                        with TWELVE_DATA_IMPORT_LOCK_V608:',
    )
    replace_exact(
        server,
        '                                now_utc=datetime.now(timezone.utc).replace(microsecond=0),\n'
        '                                strategy_replay_requested=True,\n'
        '                            )',
        '                                now_utc=datetime.now(timezone.utc).replace(microsecond=0),\n'
        '                                strategy_replay_requested=True,\n'
        '                                adaptive_strategy_catalogue=adaptive_catalogue,\n'
        '                                adaptive_catalogue_status=catalogue_status,\n'
        '                            )',
    )

    compile_paths = [
        root / "tools" / "adaptive_multi_symbol_strategy_selector_v624.py",
        root / "tools" / "twelvedata_multi_symbol_bundle_v622.py",
        root / "tools" / "twelvedata_multi_symbol_portfolio_replay_v621.py",
        root / "tools" / "local_server.py",
    ]
    for path in compile_paths:
        if not path.is_file():
            raise SystemExit("V624_SOURCE_FILE_MISSING:" + path.name)
    print("V624_OVERLAY_APPLIED=1")
    print("V624_SOURCE_FILES=6")
    print("V624_GET_ENDPOINT=/api/adaptive-multi-symbol-selection-v624")
    print("V624_DASHBOARD_CARD=1")
    print("V624_RAW_OHLCV_PERSISTED=0")


if __name__ == "__main__":
    main()
