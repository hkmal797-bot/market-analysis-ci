# V765–V772 exact-source validation

The focused workflow checks the exact private source commit `79dd75cfeaf527b8c8f1eb056455f2196aaae749` on both Windows and Ubuntu.

It compiles the shared EODHD account probe cache and its tests, then runs the existing V704–V764 regression groups plus the V765 cache unit suite and read-only HTTP integration test. The integration test uses a fake account checker and an empty Alpaca credential vault; it does not contact EODHD or submit orders.
