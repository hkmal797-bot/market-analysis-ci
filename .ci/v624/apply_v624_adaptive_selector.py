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
        '    replay_status = ("BENCHMARK_AND_STRATEGY_REPLAY_COMPLETED"\n'
        '                     if strategy_replay["performed"]\n'
        '                     else "BENCHMARK_COMPLETED_STRATEGY_REPLAY_WITHHELD")',
        '    adaptive_status = adaptive_selection.get("status")\n'
        '    replay_status = (\n'
        '        "BENCHMARK_AND_ADAPTIVE_SELECTION_COMPLETED_RESEARCH_ONLY"\n'
        '        if adaptive_status == "RESEARCH_CANDIDATE_PASSED_THREE_STAGE_OUT_OF_SAMPLE"\n'
        '        else "BENCHMARK_COMPLETED_ADAPTIVE_SELECTION_WITHHELD"\n'
        '        if isinstance(adaptive_status, str) and adaptive_status.startswith("SELECTION_WITHHELD_")\n'
        '        else "BENCHMARK_AND_STRATEGY_REPLAY_COMPLETED"\n'
        '        if strategy_replay["performed"]\n'
        '        else "BENCHMARK_COMPLETED_STRATEGY_REPLAY_WITHHELD"\n'
        '    )',
    )
    replace_exact(
        v622,
        '        "strategy_replay": strategy_replay,\n'
        '        "benchmark_vs_strategy_comparison": comparison,',
        '        "strategy_replay": strategy_replay,\n'
        '        "adaptive_strategy_selection_v624": adaptive_selection,\n'
        '        "benchmark_vs_strategy_comparison": comparison,',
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
    print("V624_SOURCE_FILES=4")
    print("V624_GET_ENDPOINT=/api/adaptive-multi-symbol-selection-v624")
    print("V624_RAW_OHLCV_PERSISTED=0")


if __name__ == "__main__":
    main()
