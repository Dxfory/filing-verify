# Contributing

Thank you for considering a contribution to `filing-verify`.

## Development setup

```bash
uv sync --dev
uv run pytest -q
uv run filing-verify demo
```

Python 3.11 or newer is required. The project uses `uv` and `pyproject.toml`.

## Scope for v0.1

- Keep the checker deterministic and offline.
- Do not add LLM calls, API-key parameters, telemetry, or default network access.
- Do not add PyMuPDF (`fitz`) or any AGPL/GPL dependency.
- Core PDF text extraction uses `pypdf`. Optional extras may use MIT-licensed `pdfplumber` or `rapidfuzz`.
- Do not bundle third-party SEC filing full text. Fixtures must be self-authored synthetic text.

## Tests

Add or update tests for behavior changes. Required coverage includes quote location, numeric rules, readers, CLI exit codes, report rendering, and license hygiene.

Run the full suite before submitting a change:

```bash
uv run pytest -q
```

## Pull requests

Describe the behavior change, the tests that cover it, and any user-facing CLI or report changes. Keep the public README free of marketing claims and internal references.

## License

By contributing, you agree that your contributions are licensed under Apache-2.0.
