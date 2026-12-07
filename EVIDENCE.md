# Evidence register

- E000: user-selected XAUT data foundation scope and 18-family input map; design, not empirical evidence.
- E001: official documentation links in SOURCE_REGISTRY.md; planned sources, not runtime evidence.
- E002: starter offline structural checks and synthetic test results (see packaging verification below). No real feed test.
- Runtime evidence rows to append: evidence_id | UTC time | environment | source/instrument/channel | command (redacted) | observed status/count | source schema/version | data hash/manifest pointer | quality limitations | gate.

No raw exchange data or credentials in this file or Git. Any external artifacts require permission and persistent storage outside Git.

## Packaging verification
Python 3.13.5: `python scripts/check_contracts.py` PASS (18 families, 24 capabilities, 14 REST probe definitions); `python -m unittest discover -s tests -v` PASS (8 offline tests). Initial generated probe syntax error was corrected and the full offline test suite rerun. Python 3.12 / GitHub Actions / Codex Cloud / live API / data permissions / independent review: NOT_RUN.
