---
type: memory
topic: decisions
updated: 2026-12-11
sources: [RCPB-1]
---
# Decisions

- Skeleton tests in `app/tests/` that contradict a ticket's stated behaviour (for example `test_vision.py` parse and error-text asserts): the ticket wins; change only the conflicting asserts, keep every other test, list each change with its ticket line in the PR. Unreviewed: follow it, and flag it again. Assumed in RCPB-1.
