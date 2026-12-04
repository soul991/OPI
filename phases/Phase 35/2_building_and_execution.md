# Phase 35 execution

## Baseline

The initial fresh HTTPS clone was 1c2bf30fb309fa7e4e62d2a5f7bbed2e85055664. Python 3.11.18 and the hash-required install reproduced 857 passed, 0 failed, 28 warnings. The independent verifier gave 115 passes, one warning and zero failures. An exploratory run saw an in-progress Phase 35 directory and failed the phase-file check. The clean rerun excluded that directory. The warning concerns the empty historical GMP backfill. [Original verifier output](verify_start.txt)

On resumption, main had advanced to 67e25218e480351267b6a7d4284f17d844b83ac2. A second fresh clone passed 857 tests with 28 warnings, and the verifier gave 116 passes, one warning and zero failures. Matangi Rubber added one grounding check. Both tracker files were byte-identical to each base at its committed IST cutoff (3 and 4 December respectively). Both had n=12, MAE 5.1992 pp and a separate n=13 comparison at 5.2962 pp. The rebase retained the Matangi forecast and regenerated the tracker after applying only the Foodlink outcome to the updated prediction log. [Rebased verifier output](verify_start_rebased.txt)

GitHub supplied the following merge SHAs. Each passed `git merge-base --is-ancestor <sha> origin/main`.

| PR | Merge |
|---|---|
| 48 | 98a40c19e361ebc226e855a0a3d97df0ca8253f5 |
| 49 | 92663dcfd98090b70bbeacf5f76c02ef407988ad |
| 50 | a12f2bf8a4d4902eab363698cb061d8d865ce9f7 |
| 51 | 23efd015327ac5789aef8a1649f2b612885a580c |

Ten Phase 34 claims were checked against primary repository artifacts, including the 744-row master, 731 legacy rows, nine price corrections and 149-row holdout. The Phase 33–34 data diff covered the HD Fire manifest, master, corrections and promotions. The saved HD Fire bytes matched the revised digest. [Claim checks](prior_phase_recheck.csv)

## Implementation and evidence

- The queued-announcement regression from f3683a2 failed on dispatch-SHA checkout and passed after branch-ref checkout. Notify and daily share the serialized writer group. Daily also checks out the branch tip before reading alert state.
- For HDFC, the final-day tables from Markets Guruji and A Digital Blogger independently distinguish shares offered from subscriptions in times. They agree on QIB 192.26×, NII 195.15× and overall 82.99×. For Vidya Wires, the NSE-hosted allotment notice and BSE notice identify dual listing. NSE EQ market data and IPO Atlas independently show the NSE open of ₹52.00. BSE’s designated allotment role and ₹52.13 opening explain the old target. The five cell changes carry manifest digests in the append-only ledger. Source bytes were downloaded programmatically, separately by URL. [Master correction ledger](../../data/master_corrections.csv)
- The guarded HTTPS adapter opens a pool for the validated numeric IP, preserves the HTTP Host, TLS server name and certificate identity, and repeats validation on redirect hops. GET and POST tests inspect the destination when the simulated resolver changes its answer. Existing rejection, body-limit and redirect tests still apply.
- Recompiled Python 3.11 dependency hashes with pip-tools. The updated pins are certifi 2026.11.20, Pillow 13.0.0, soupsieve 4.1.4 and urllib3 2.8.0. Streamlit 1.68.0 permits Pillow 13. The isolated hashed installation passed `pip check`. A pip-audit scan of all 59 resolved packages reported zero known vulnerabilities. The ingest, opening-price and validation parser suites passed 76 tests with the new pins before the new regression cases.
- The old InvestorGain extractor concatenated date, time, subscription and status badges. The saved cells read `23-Nov 22:37Sub: 1.52xC` (Mahanadi) and `20-Nov 23:37Sub: 17.68xC` (Crystal). Commits d507166 and 0a53990 already repaired validation and extraction on 30 November. The two actual snapshots now replay to 0.00% at 22:37 and 5.33% at 23:37 on their respective closing dates. On this base the relevant paired November 25 score failures are CSV lines 1439 and 1442. Daily checks the written ledger after score attempts and retries failed coverage alerts, suppressing a repeated successful alert for the same issuer and listing date. Historical misses remain in the ledger.
- Foodlink’s 3 December pending snapshot had no exchange opening table. On the 4 December upstream retry, Chittorgarh had the NSE open but Yahoo’s first available bar was dated 4 December. Groww discovery lacked the article's actual suffix. Adding that suffix allowed a live retry of the normal Tier 2b recorder. Chittorgarh and Groww independently reported ₹192.00 on NSE, with zero price difference. A02 verified the evidence before the recorder updated the outcome. Both snapshots and manifests are committed alongside the original pending evidence. [Verified Foodlink manifest](../../data/evidence/actuals/2026-12-03_foodlink-f-b-holdings-india_chittorgarh_tier2b.manifest.20261203T203640545498Z.json)
- The prospective policy revalidates evidence from disk. Master rows, logged forwards and recorded misses reserve the first 30 issuer/date slots. A late or missing forecast holds its slot open. Duplicate rows cannot advance the count. Monthly fitting, formal reporting and model promotion enforce the floor. Promotion additionally requires all 30 paired predictions and the existing artifact and statistical checks. Each historical challenger window reports its denominator and excludes sparse windows from pooled metrics.
- The working-tree privacy scan read tracked and new non-ignored files as bytes. It checked complete Telegram, GitHub, Google and OpenAI-style token patterns, the historical chat ID and numeric chat-ID contexts. It found zero token patterns and nine accepted historical chat-ID occurrences across four immutable phase documents. Other numeric candidates in those contexts were a bot ID and workflow run ID. The setup guard and its two documented fake examples remain. This scan does not establish production permissions. [Privacy inventory and allowed cases](../../audit_codex/14_privacy_scan.md)

## Reproduction

Use an isolated clone for the baseline and separate virtual environments for the original and updated locks. Rebuild dated outputs with their recorded as-of date.

```sh
python3.11 -m venv .venv311
. .venv311/bin/activate
pip install --require-hashes -r requirements.lock
pip check
pytest -q
python scripts/verify_all.py
python scripts/build_accuracy_tracker.py --as-of 2026-12-04
python scripts/final_evaluation.py
python -c 'from opi.report import render_dashboard_html; render_dashboard_html()'
python scripts/ci_local.py
```

To reproduce the targeted lock solve, seed pip-compile with the committed base lock, use all original package names as inputs, and run `pip-compile --generate-hashes -P certifi -P pillow -P soupsieve -P urllib3 -P streamlit`. Only those five package/hash blocks changed in the cross-platform lock.

## Final verification

The first integrated run exposed a missing per-issuer results table and a UTC-runner test that assumed only the scorer checked timing. The verdict now includes the ledger-generated table. The test exercises both the scoring and closing-alert cutoffs under its fixed clock with mocked delivery. The complete suite and both verifier suites subsequently passed 868 tests. [Complete verifier output](verify_end.txt)

The isolated CI daily run passed. It observed Monomark Engineering awaiting closing-day scoring and the two previously recorded missed listings. The extra verifier passed all seven checks. Telegram credentials were unset for this run.
