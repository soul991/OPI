# Phase 36 gate A

The morning audit started at 11:29 IST on 9 December 2026 from a fresh clone of main at `5e64f77`, a descendant of `595710a`. Python 3.11.18 installed requirements.lock with hash enforcement. The normal suite passed all 877 tests (22 warnings). Two isolated UTC-host runs at 4 December 19:00Z and 5 December 00:30Z each passed all 877 tests (23 warnings).

The baseline verifier returned 126 passes, one existing warning and zero failures. Its evidence checks expand with the forward ledger. The warning concerns the empty historical GMP backfill. The generated tracker and summary matched main byte for byte at the 9 December reporting cutoff. The data diff since the Phase 35B merge comprises operational evidence and runner outputs.

The audit covers issue #56, the first independent listing, and delivery of the announce, preview and listing stages. Use the immutable forecast timestamp and verify the actual on the forecast's exchange. Retain the n=30 evaluation gate.
