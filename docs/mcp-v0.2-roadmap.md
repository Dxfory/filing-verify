# MCP v0.2 roadmap

This note describes the planned v0.2 wrapper. It is not implemented in v0.1.

## Goal

Expose the existing deterministic core through a **local stdio-only** Model Context Protocol server. The server remains offline: no hosted model calls, no API keys, no telemetry, and no default network access.

## Tools

### `verify_citations`

Inputs: a document path under an allowed root, and claims in the v0.1 JSON or Markdown-table shape.

Output: the same three-state report as `filing-verify check` (`VERIFIED`, `MISMATCH`, `UNVERIFIED`), including recomputed formulas and the standing notice that these states reflect citation and numeric matching only.

### `locate_claim`

Inputs: a document path under an allowed root, and a quote string.

Output: exact single-page match locations, or an unverified result with flags such as `ambiguous_multiple_matches` or `cross_page_quote`. Fuzzy matches remain hints and never become `VERIFIED`.

## Directory restriction

- The server is started with an explicit allowed-directory root.
- Every requested path is resolved and must stay inside that root.
- Symlinks are rejected.
- Paths that resolve outside the allowed root are rejected.
- The server is read-only: it returns verdicts and excerpts; it does not write, delete, or upload files.

## Excerpt length cap

Returned excerpts are capped to a fixed maximum length so a client cannot pull an entire filing through a single tool call. Location metadata (page, paragraph or line, character offsets) remains available even when the excerpt is truncated.

## Read-only verdicts

v0.2 does not change source documents, does not rewrite claims, and does not promote a fuzzy hint to `VERIFIED`. Verdict rules stay identical to v0.1.

## Context-privacy warning

MCP clients may send returned excerpts to model context. Do not point the server at non-public materials, confidential filings, or personal data. Operators should assume any returned excerpt can leave the local machine once a client forwards it to a model.

v0.2 continues the v0.1 rule of zero telemetry.
