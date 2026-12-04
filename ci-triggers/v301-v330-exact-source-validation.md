# V301–V330 exact-source validation trigger

This small record opens a tagged pull request so the focused cross-platform jobs introduced in `private-ci.yml` execute against the immutable MarketAnalysis_AI source commit `88ea0f29e0036b189f57e94cf77d83a5d2fceff4`.

The jobs compile the admission-case service and module, run the engine/API/Windows-installer contract tests on Ubuntu and Windows, and parse the dashboard JavaScript. They validate report composition only; they do not authenticate provider rights or enable data admission, research decisions, Paper orders, or Live trading.

The dedicated `.github/workflows/v301-v330-data-admission-case.yml` workflow is now enabled on the default branch; this pull request triggers its Ubuntu and Windows matrix against the same immutable source commit.
