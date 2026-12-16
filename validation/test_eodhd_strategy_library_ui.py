#!/usr/bin/env python3
"""Exact-source UI contract checks for the EODHD-only Strategy Library page."""
from __future__ import annotations

import argparse
import re
from pathlib import Path


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAIL: {message}")
    print(f"PASS: {message}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, required=True)
    args = parser.parse_args()
    root = args.source_root.resolve()
    page_path = root / "apps/research-command-center/strategy-library.html"
    server_path = root / "tools/local_server.py"

    require(page_path.is_file(), "Strategy Library UI source exists")
    require(server_path.is_file(), "local server source exists")

    html = page_path.read_text(encoding="utf-8")
    server = server_path.read_text(encoding="utf-8")
    lower = html.casefold()

    match = re.search(
        r'<section\b[^>]*id="market-provider-policy"[^>]*>(.*?)</section>',
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    require(match is not None, "dedicated market-provider policy section exists")
    policy = match.group(1)
    policy_lower = policy.casefold()

    require("eodhd only" in policy_lower, "visible provider policy explicitly says EODHD only")
    require("subscription entitlement" in policy_lower, "subscription entitlement is not inferred")
    require("session completeness" in policy_lower, "session completeness remains an independent admission gate")
    require("dataset is admitted" in policy_lower, "data admission remains gated")
    require(
        not re.search(r"<(?:input|select|button|form)\b", policy, flags=re.IGNORECASE),
        "provider policy section exposes no legacy credential or import controls",
    )

    retired_tokens = (
        "twelve data",
        "twelvedata",
        "twelve_data",
        "api.twelvedata",
    )
    for token in retired_tokens:
        require(token not in lower, f"retired-provider UI token absent: {token}")

    require(
        'if request_path == "/strategy-library":' in server
        and 'dashboard.parent / "strategy-library.html"' in server,
        "local Strategy Library route serves the checked page",
    )
    require(
        'request_path == "/api/strategy-library"' in server
        and "from tools.strategy_library import get_strategy_library" in server,
        "strategy-family data is loaded through the local API",
    )
    print("RESULT: EODHD_STRATEGY_LIBRARY_UI_CONTRACT=PASS")


if __name__ == "__main__":
    main()
