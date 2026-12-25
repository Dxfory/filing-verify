---
name: Bug report
about: Report a defect in filing-verify
title: "[bug] "
labels: bug
---

## Summary

A clear description of the unexpected behavior.

## Steps to reproduce

1. Document path and format (`.md`, `.txt`, `.html`, `.pdf`)
2. Claims file or `--quote` text
3. Command that was run

```bash
filing-verify check --doc path/to/filing.md --claims path/to/claims.json --format md
```

## Expected result

Include the expected verdict (`VERIFIED`, `MISMATCH`, or `UNVERIFIED`) and exit code if relevant.

## Actual result

Include the report excerpt, stderr, and exit code.

## Environment

- filing-verify version:
- Python version:
- OS:
- Install method (`uv`, `uvx`, editable clone):

## Additional context

Do not attach non-public filings. A short self-authored excerpt is enough.
