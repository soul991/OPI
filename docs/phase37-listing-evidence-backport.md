# Phase 37 listing evidence backport

This backport preserves the reviewed evidence for two NSE listing opens without merging the Phase 37 review branch or invoking the live notification scheduler. The inputs are the immutable snapshot bytes and matching manifests from its integrated review (commit bd1e2b93), reconciled against OPI's previously pending Chittorgarh captures. Groww and Chittorgarh were collected independently. The publisher's own date and issuer must match; the code binds each Groww quotation to its named exchange instead of assuming the exchange of the headline.

| IPO | Listing date (IST) | Frozen prediction | NSE offer → open | Verified gain | Absolute miss |
| --- | --- | ---: | ---: | ---: | ---: |
| Monomark Engineering (India) | 2026-12-09 | +34.48% | ₹65 → ₹77.00 | +18.46% | 16.02 pp |
| Encube Ethicals | 2026-12-10 | +36.09% | ₹657 → ₹945.00 | +43.84% | 7.75 pp |

[Monomark: Chittorgarh](https://www.chittorgarh.com/ipo/monomark-engineering-ipo/2972/), [Groww](https://groww.in/blog/monomark-engineering-ipo-lists-at-24-premium-on-bse).
[Encube: Chittorgarh](https://www.chittorgarh.com/ipo/encube-ethicals-ipo/3211/), [Groww](https://groww.in/blog/encube-ethicals-ipo-lists-at-45-premium-on-bse).
The higher BSE prices are not used. Source metadata is in the immutable Tier 2b manifests. Tier 2b qualifies as a two-publisher cross-check, not an exchange bhavcopy claim. The manifest access timestamps on the promoted snapshots are the earlier replay's processing time; the original Chittorgarh acquisition times are preserved in the pending manifests. No historical alerts are replayed.

Encube also needs the matching Nifty audit evidence from the [NSE December 10 archive](https://archives.nseindia.com/content/indices/ind_close_all_10122026.csv) and [December 9 comparison archive](https://archives.nseindia.com/content/indices/ind_close_all_09122026.csv): 25,719.45 versus 25,963.35, or −0.94%. This is outcome-day context; it is not an input to either frozen forecast.

The forward log changes only the two actual gains and their evidence notes. Regenerate the accuracy tracker after combining any generator change. Regression tests use the saved bytes with the existing Tier 2b recording entry point, including the listing-day 16:00 IST cutoff, and never call a live provider.
