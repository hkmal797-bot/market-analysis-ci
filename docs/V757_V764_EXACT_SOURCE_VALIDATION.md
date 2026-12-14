# V757–V764 exact-source validation

The workflow checks private commit `9f85286c169a8d560f22a8e7f7e2782d60672631` on both Windows and Ubuntu. It compiles the new EODHD capability module and runs its unit, local HTTP, and Arabic dashboard checks alongside the V704–V756 regression suites.

No API key is written to workflow logs or test fixtures. The local HTTP test uses an empty credential vault and performs no external provider request.
