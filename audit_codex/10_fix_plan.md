# Audit remediation plan

Base: main at 92663dc, following merge commits 98a40c1 and 92663dc. Each implementation commit carries its finding ID. Regression tests run offline in Python 3.11. Production schedules, data and artifacts are outside the implementation scope.

| Finding | Disposition | Work or decision |
|---|---|---|
| OPI-01 | FIX | Delivered by Phase 34 merge. The scheduled job has read access to contents and write access to issues. The manual job owns promotion. Existing workflow tests passed. |
| OPI-02 | FIX | Document calibration overlap, forward eligibility and the proposed promotion floor in a draft for owner approval. A fresh independent cohort remains an owner decision. |
| OPI-03 | FIX | Require the strict correction-aware manifest verifier before formatting or sending listing alerts. Exercise missing and corrupt evidence and use actual evidence in positive fixtures. |
| OPI-04 | FIX | Identify the tracker’s strict forward metric as the headline in public documentation. Preserve the inclusive historical metric as a separately labelled comparison. |
| OPI-05 | FIX | Retire the legacy CLI that overwrites the frozen holdout and remove model-regeneration fallbacks from daily and notify jobs. Preserve importable model classes. |
| OPI-06 | OWNER | Establish the original subscription units for the HDFC row. Correction or quarantine changes the training population. |
| OPI-07 | FIX | Atomically reserve normalized issuer and stage before network delivery. Retain sent or uncertain claims and test overlapping callers with a mock. |
| OPI-08 | FIX | Persist actual and operational log updates together with the alert and evidence changes in notify.yml. |
| OPI-09 | OWNER | Approve a separate dependency migration, particularly the Pillow major-version change and soupsieve compatibility target. Validate capture/parser and archive outputs before changing the lockfile. |
| OPI-10 | FIX | Correct the README training cutoff and label the historical replay overlap. |
| OPI-11 | OWNER | Choose a policy for sparse historical windows: skipping changes evaluation coverage, and feature removal or imputation changes the model inputs. Keep this decision out of a no-retraining change. |
| OPI-12 | FIX | Surface exhausted delivery attempts as stage failures for the workflow failure handler. |
| OPI-13 | OWNER | Choose and provision deployment egress controls or approve a transport change that binds DNS resolution across HTTPS, proxies and response streaming. |
| OPI-14 | FIX | Cross-check the effective gain against the verified opening price and prediction issue price before accepting a promotion. |
| OPI-15 | OWNER | Preserve the accepted legacy rounding exception. |
| OPI-16 | WONTFIX | Reordering the master violates the provenance/index convention. Time-window consumers must sort their input. |
| OPI-17 | FIX | Add a documentation assertion for the actual research provider and workflow configuration. |
| OPI-18 | OWNER | Inspect deployed Catalyst permissions and run history. |
| OPI-19 | OWNER | Identify the intended listing venue before correcting Vidya Wires. |
| OPI-20 | OWNER | Privately identify the historical chat ID and decide whether it requires replacement. |
| Tracker automation | FIX | Run the generator after daily capture, share writer concurrency with the watchdog and retry fetch/rebase/push without force. |
