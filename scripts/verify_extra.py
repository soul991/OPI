#!/usr/bin/env python3
"""verify_extra.py - Phase 12 independent checks (read-only). Do NOT edit to make a check pass.
Usage: python scripts/verify_extra.py [repo_root]
Catches: report numbers that contradict the prediction log, wrong evidence notes,
hard-coded dated numeric constants in code, missing market evidence for cited market moves."""
import csv, json, re, sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else Path(__file__).resolve().parents[1]).resolve()
res = []
def rec(status, name, detail=""):
    res.append((status, name, detail)); print(f"[{status}] {name:<88} {detail}")

# ---- load log
log = list(csv.DictReader(open(ROOT / "predictions/prediction_log.csv", encoding="utf-8")))
fwd = {}
for r in log:
    if r["status"] == "FORWARD":
        f = json.loads(r["features_snapshot_json"]); f["_row"] = r; fwd[r["company"]] = f

sorted_fwd = sorted(fwd.keys(), key=len, reverse=True)

def company_matches_cell(comp: str, cell: str) -> bool:
    c_lower = comp.lower()
    if c_lower in cell:
        return True
    clean = re.sub(r"\b(limited|ltd|india|ipo)\b", "", c_lower).strip()
    tokens = [tk for tk in re.split(r"\W+", clean) if tk]
    if len(tokens) >= 2:
        return all(re.search(r"\b" + re.escape(tk) + r"\b", cell) for tk in tokens)
    elif len(tokens) == 1:
        return bool(re.search(r"\b" + re.escape(tokens[0]) + r"\b", cell))
    return False

def company_err_match(comp: str, err_text: str) -> bool:
    clean = re.sub(r"\b(limited|ltd|india|ipo)\b", "", comp.lower()).strip()
    tokens = [tk for tk in re.split(r"\W+", clean) if tk]
    return any(tk in err_text.lower() for tk in tokens) if tokens else (comp.lower() in err_text.lower())

def who(line):
    """company a line is about: table row -> first cell; heading -> heading text; else None (keep context)"""
    t = line.strip()
    if t.startswith("|"):
        cell = t.strip("|").split("|")[0].lower()
    elif t.startswith("#"):
        cell = t.lower()
    else:
        return None
    for comp in sorted_fwd:
        if company_matches_cell(comp, cell):
            return comp
    return None

# ---- docs in scope: Phase 11 onward
docs = [p for p in (ROOT / "phases").glob("Phase *")
        if (m := re.fullmatch(r"Phase ([0-9]+)[A-Za-z]*", p.name)) and int(m[1]) >= 11]
md_files = [m for d in docs for m in d.glob("*.md") if not m.name.startswith("1_planning")]
def errata_block(path):
    """text of the file's top '## ERRATA' block (historical files may only be corrected this way)"""
    t = path.read_text(encoding="utf-8").splitlines()
    out, on = [], False
    for ln in t[:120]:
        if ln.startswith("## ERRATA"): on = True; continue
        if on and (ln.startswith("## ") or ln.strip() == "---"): break
        if on: out.append(ln)
    return "\n".join(out)
ERR = {m: errata_block(m) for m in md_files}
def quoted_out(line):
    return re.sub(r'"[^"]*"|`[^`]*`', " ", line)
FIELD = {"qib": "sub_qib", "nii": "sub_nii", "retail": "sub_retail", "total": "sub_total"}
pat = re.compile(r"\b(QIB|NII|Retail|Total)\b[^0-9\n]{0,25}?(\d+(?:\.\d+)?)\s*x", re.I)

# 1. subscription multiples in prose/tables must equal the log for the company in context
bad = []
for m in md_files:
    cur = None
    for i, line in enumerate(m.read_text(encoding="utf-8").splitlines(), 1):
        cur = who(line) or cur
        if cur is None: continue
        for fld, val in pat.findall(line):
            truth = fwd[cur].get(FIELD[fld.lower()])
            if truth is None: continue
            if val in ERR[m] and company_err_match(cur, ERR[m]): continue  # corrected by ERRATA
            if abs(float(val) - float(truth)) > 0.06 and not re.search(r"(100|>|≥|over|above|\+)", line[max(0,line.find(val)-6):line.find(val)]):
                bad.append(f"{m.relative_to(ROOT)}:{i} {cur} {fld} {val}x != log {truth}x")
rec("FAIL" if bad else "PASS", "subscription figures in Phase 11+ reports equal prediction_log values", f"{len(bad)} mismatches")
for b in bad[:20]: print("      ", b)

# 2. exchange/evidence notes (a wrong figure in an immutable older file is accepted only if its top ERRATA block names it): HD Fire's BSE code must not be reused for other companies
bad = []
for m in md_files:
    for i, line in enumerate(m.read_text(encoding="utf-8").splitlines(), 1):
        if "544994" in line and "544994" not in ERR[m] and who(line) not in (None, "HD Fire Protect Limited"):
            bad.append(f"{m.relative_to(ROOT)}:{i}")
rec("FAIL" if bad else "PASS", "no company other than HD Fire cites BSE code 544994", f"{len(bad)} lines")
for b in bad[:10]: print("      ", b)

# 3. hard-coded dated numeric constants in code (data must be computed from evidence files)
rx = re.compile(r"""["']20\d\d-\d\d-\d\d["']\s*:\s*-?\d+\.\d+""")
bad = []
for p in list((ROOT / "scripts").glob("*.py")) + list((ROOT / "opi").glob("*.py")):
    for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if rx.search(line): bad.append(f"{p.relative_to(ROOT)}:{i}")
rec("FAIL" if bad else "PASS", "no hard-coded dated numeric constants in scripts/ or opi/", f"{len(bad)} lines")
for b in bad[:10]: print("      ", b)

# 4. any market move cited for a listing date needs a parsed market evidence file for that date
need = sorted({r["listing_date"] for r in (v["_row"] for v in fwd.values()) if r["actual_gain_pct"]})
missing = []
for d in need:
    ok = False
    for p in (ROOT / "data/evidence/market").glob(f"{d}*.json"):
        try:
            j = json.loads(p.read_text()); ok = ok or ("nifty_close" in j and any(k in j for k in ("nifty_prev_close", "nifty_day_return_pct")))
        except Exception: pass
    if not ok: missing.append(d)
rec("FAIL" if missing else "PASS", "each listed date has a parsed Nifty evidence file (close + prev close or day return)", f"missing: {', '.join(missing) or 'none'}")

# 5. explicit contradictions: a report line saying an IPO had "only"/"low" demand while log shows >50x in same file
bad = []
for m in md_files:
    cur = None
    for i, line in enumerate(m.read_text(encoding="utf-8").splitlines(), 1):
        cur = who(line) or cur
        if cur and not company_err_match(cur, ERR[m]) and re.search(r"\b(only|tepid|subdued|weak)\b[^.\n]{0,40}(subscription|demand)", quoted_out(line), re.I):
            q = fwd[cur].get("sub_qib") or 0
            if q > 50: bad.append(f"{m.relative_to(ROOT)}:{i} {cur} described weak but QIB={q}x")
rec("FAIL" if bad else "PASS", "no 'weak/only/subdued demand' text for IPOs with QIB > 50x", f"{len(bad)} lines")
for b in bad[:10]: print("      ", b)

# 6. README coverage numbers reconcile (two different champion coverage figures must be explained)
rd = (ROOT / "README.md").read_text(encoding="utf-8")
both = "91.2%" in rd and "87.94%" in rd
explained = bool(re.search(r"(differ|reconcil|different (protocol|sample|window))", rd, re.I))
rec("WARN" if both and not explained else "PASS", "README's two champion coverage figures (91.2% vs 87.94%) are reconciled in text", "")

# 7. secrets
import subprocess
secret_patterns = [
    r"sk-or-v1-[A-Za-z0-9]{20,}",
    r"AIzaSy[A-Za-z0-9_-]{33}",
    r"(?:bot)?[0-9]{9,10}:[A-Za-z0-9_-]{35}",
]
secret_hits = []
for p in secret_patterns:
    g = subprocess.run(["git", "grep", "-nE", p], cwd=ROOT, capture_output=True, text=True)
    if g.stdout.strip():
        for line in g.stdout.strip().splitlines():
            if any(w in line.lower() for w in ("fake", "dummy", "sample", "redacted", "regex", "pattern")):
                continue
            secret_hits.append(line)
rec("FAIL" if secret_hits else "PASS", "no secret key material (OpenRouter, Gemini, Telegram) in tracked files", f"{len(secret_hits)} hits" if secret_hits else "")

if __name__ == "__main__":
    n = lambda s: sum(1 for r in res if r[0] == s)
    print(f"\nSUMMARY: {n('PASS')} pass, {n('WARN')} warn, {n('FAIL')} fail")
    sys.exit(1 if n("FAIL") else 0)
