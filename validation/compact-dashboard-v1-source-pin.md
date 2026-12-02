# Compact Dashboard V1 validation trigger

This marker pull request requests exact-source validation of the private MarketAnalysis AI change.

Pinned source commit: dbd96a2f7fdfcc0738edb0b9422a6e4843e938e0

The workflow checks:
- Exact source SHA before tests.
- Compact dashboard structural contracts.
- Complete Python test suite on Ubuntu.
- Dashboard JavaScript syntax with Node.
- Focused dashboard and local service contracts on Windows.

This file is a CI trigger marker only. It does not change runtime behavior.
