# V624 public CI overlay

This overlay is applied only inside the public CI runner to the exact private-source
checkout. It adds a three-stage adaptive multi-symbol walk-forward selector and
exposes its latest archived research result through a read-only API.

The selector materializes only fully reviewed catalogue entries with confirmed
research-compatible licences. It ranks on the first 60% of synchronized bars,
checks the provisional leader on the next 20%, then tests it once on the final
untouched 20% against a matched equal-weight buy-and-hold benchmark.

The result remains research-only. It does not admit data, approve or promote a
strategy, authorize paper/live trading, contact a broker, or persist raw OHLCV.
The overlay does not modify the private repository.
