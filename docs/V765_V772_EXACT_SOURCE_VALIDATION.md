# V765–V772 exact-source validation

The focused workflow checks the exact private source commit `bf2d41a8a40303ca116a51ae0c0f93507bbbbc45` on both Windows and Ubuntu.

It compiles the shared EODHD account probe cache and its tests, then runs the existing V704–V764 regression groups plus the V765 cache unit suite and read-only HTTP integration test. The integration test uses a fake account checker and an empty Alpaca credential vault; it does not contact EODHD or submit orders.
