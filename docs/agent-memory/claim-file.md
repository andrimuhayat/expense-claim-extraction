---
type: memory
topic: claim-file
updated: 2026-12-12
sources: [RCPC-5]
---
# Claim file

- In `app/xlsx_writer.py`, write every request or receipt string through `_put_text`, the rate-table codes included, and refuse or escape `"` in any value pasted into a formula. Learned in RCPC-5.
