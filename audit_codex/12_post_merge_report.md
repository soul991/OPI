# Post-merge cleanup

The cleanup starts from `998e4d0` on 3 December 2026. The owner reports that the repository is public and the `model-promotion` environment has a tested required-reviewer gate and a main-only deployment policy. The earlier closeout describes the configuration at the time of PR #50. This update records the owner’s subsequent confirmation.

## CI and monthly retention

Both monthly artifact uploads now use 14-day retention. Removing those two added lines reproduces the previous workflow byte for byte. This applies to future uploads. The current storage quota was outside this review.

```diff
         with:
+          retention-days: 14
           name: monthly-shadow-audit-artifacts
@@
         with:
+          retention-days: 14
           name: model-promotion-artifacts
```

The new PR workflow runs on `pull_request` and `workflow_dispatch`. It grants contents read, checks out full history without persisting credentials, installs the hashed lockfile using the Python version in `.python-version`, runs pytest and runs the independent verifier. Its 30-minute job uses SHA-pinned actions. Canary retains the sole hash-install exemption.

## Privacy

The documentation guard rejects numeric chat IDs in a chat-ID context except for two explicitly allowed fake examples. Six temporary-file cases cover signed and unsigned IDs and three spellings. The tests now build key-shaped samples at runtime. The scan found zero complete provider-key, Telegram-token or GitHub-token patterns in the tracked tree. Nine occurrences of the historical chat ID remain across four immutable phase documents by owner decision. Public history and archived source material retain their original contents. See the file-level counts and detection limits in [the privacy scan](14_privacy_scan.md).

## Alert and prediction reconciliation

At `998e4d0` the ledger had 16 alerts, the log had 20 prediction rows and the master contained 744 rows. Matching used the application’s normalized issuer name and, when present, the alert’s listing date. A qualifying FORWARD score had to precede the listing date in India. Two alerts matched the same Foodlink F&B forecast logged on 30 November, ahead of its 3 December listing. Its announce and preview alerts preceded the forecast itself. None of the alert issuers matched a master row.

The remaining 14 alerts lacked a matching prediction. Rows refer to the CSV with its header as row 1.

| CSV row | Issuer | Stage | Listed or scheduled date |
|---:|---|---|---|
| 2 | Mahanadi Coalfields | announce | 27 Nov |
| 3 | Crystal Crop Protection | announce | 26 Nov |
| 4 | Integris Medtech | announce | 4 Dec |
| 6 | Monomark Engineering (India) | announce | 9 Dec |
| 7 | Matangi Rubber | announce | 8 Dec |
| 8 | Swara Baby Products | announce | 9 Dec |
| 9 | Integris Medtech | announce | 11 Dec |
| 10 | Encube Ethicals | announce | 10 Dec |
| 12 | Tmc Transformers (India) | announce | Missing in ledger |
| 13 | Travelstack Tech | announce | 11 Dec |
| 14 | Gujarat Victory Forging | announce | 14 Dec |
| 15 | Mehta Hitech Industries | announce | 15 Dec |
| 16 | Milestone Gears | announce | 15 Dec |
| 17 | Matangi Rubber | preview | 8 Dec |

Integris Medtech has the single duplicate issuer/stage pair. Its two announce rows have different listing dates. There were **zero listing alerts**, so the ledger supplies no live proof of listing verification. All three focused mocked cases passed, covering missing evidence, a tampered snapshot and two concurrent callers contending for one delivery.

## Tracker comparison

Both generated outputs matched their committed bytes in a disposable copy. The tracker’s published comparison agrees with `forward_mae.py` at **13 results, MAE 5.2962 percentage points**. The stricter pre-listing, verified headline has **12 results, MAE 5.1992**. The historical comparison includes the grandfathered Paras Healthcare outcome. No data corrections were made.

## Open audit dispositions

| Finding | Status | Change |
|---|---|---|
| OPI-06 | OWNER | Unchanged. Verify HDFC subscription units before any data decision. |
| OPI-09 | OWNER | Unchanged. Dependency migration and parser compatibility require a separate decision. |
| OPI-11 | OWNER | Unchanged. Decide how to evaluate sparse windows. |
| OPI-13 | OWNER | Unchanged. Production egress or connection-bound DNS policy remains open. |
| OPI-15 | OWNER | Unchanged. The accepted legacy rounding exception remains. |
| OPI-16 | WONTFIX | Unchanged. Preserve master ordering for historical references. |
| OPI-18 | OWNER | The dispatch endpoint and required GitHub permissions are now documented. Effective production grants, logs and invocations remain owner checks. [Catalyst notes](15_catalyst_notes.md) |
| OPI-19 | OWNER | Unchanged. Establish the intended Vidya Wires venue. |
| OPI-20 | OWNER | Public test fixtures were replaced. The owner accepted the historical occurrences. Private identification and any operational replacement remain owner decisions. |

The owner retains alert #1 for closure and can compare the duplicate and unmatched rows with the Telegram chat. Production token permissions must be verified at the issuer. The evaluation-policy draft still needs an owner decision.

## Verification

| Completed part | Full local suite |
|---|---:|
| 1 · Final audit report | 849 passed |
| 2 · Artifact retention | 850 passed |
| 3 · Pull request CI | 851 passed |
| 4 · Privacy hygiene | 857 passed |
| 5 · Read-only comparisons | 857 passed |
| 6 · Open-item review | 857 passed |

Each run reported 29 warnings. The PR check provides the result for the exact submitted revision. Branch inventory and deletion require a separate follow-up after this PR merges.
