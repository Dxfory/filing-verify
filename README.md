# filing-verify

`filing-verify` checks whether quoted passages and reported numbers in a local filing match the source document, using deterministic citation and arithmetic rules.

## Quickstart

```bash
uvx filing-verify demo
```

Check claims against a filing:

```bash
filing-verify check --doc examples/sample_filing.md --claims examples/sample_claims.json --format md
filing-verify check --doc examples/sample_filing.md --claims examples/sample_claims.md --format json
```

Locate a quote:

```bash
filing-verify locate --doc examples/sample_filing.md --quote "Greater China | 82,378 | 64,377 | 28%" --format md
```

From a clone:

```bash
uv sync --dev
uv run filing-verify demo
uv run pytest -q
```

## Catching a summary vs line-item mismatch

A narrative summary can say that every product category grew, while the category table reports a dash for one or more lines. `filing-verify` treats `"—"`, `"— %"`, `"–"`, and `"- %"` as "not meaningful / unchanged / dash as reported". It never parses those cells as `0`.

Self-authored excerpt:

```text
| Category  | 2026    | 2025    | Change |
| Devices   | 201,183 | 200,583 | 0%     |
| Computers | 33,708  | 29,984  | 12%    |
| Tablets   | 26,694  | 26,694  | — %    |
| Wearables | 37,005  | 37,005  | — %    |
| Services  | 96,169  | 85,200  | 13%    |
```

Claim: `All product categories grew`

Result: `MISMATCH`, because Tablets and Wearables are reported as `— %`.

Year-over-year percentages are recomputed from the line items and rounded to the filing's displayed decimal places. `(82,378 - 64,377) / 64,377 = 27.9618...%` rounds to `28%`, so a reported `28%` change is a numeric match.

## What it is / What it isn't

**What it is**

- A local, offline checker for quote location and numeric reconciliation in one document.
- A three-state reporter: `VERIFIED`, `MISMATCH`, and `UNVERIFIED`.
- A citation and arithmetic tool for Markdown, TXT, HTML, and PDF filings.

**What it isn't**

- It does **not** judge investment value.
- It does **not** replace human review.
- It does **not** perform multi-document analysis.
- A text or number match does **not** establish that a conclusion is valid.

Three states reflect citation and numeric matching only. They do not establish that a conclusion is true and do not constitute financial assurance or investment advice.

## Output and exit codes

| Code | Meaning |
| ---: | --- |
| 0 | All claims `VERIFIED` |
| 1 | At least one `MISMATCH` |
| 2 | Zero `MISMATCH`, at least one `UNVERIFIED` |
| 3 | Input, file, or CLI error |

Reports can be written as JSON, Markdown, or HTML (`--format json|md|html`). HTML output is escaped and does not execute claim or document text.

`UNVERIFIED` is used when a quote is missing, ambiguous, crosses a page boundary, or was not supplied. Those results include: `Citation check only; no semantic judgment performed.`

## Roadmap

v0.2 is planned as a local stdio-only MCP server with directory restrictions. See [docs/mcp-v0.2-roadmap.md](docs/mcp-v0.2-roadmap.md).

MCP clients may send returned excerpts to model context. Do not use a future MCP wrapper with non-public materials. v0.1 has zero telemetry and no network access.

## License

Apache-2.0. See [LICENSE](LICENSE).
