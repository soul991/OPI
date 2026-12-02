# Verification log

Run against Phase 34 bccde24 with a disposable checkout in /tmp/opi_audit. Test invocations used a clean environment and the suite’s network quarantine. No workflows or external sends were invoked. Public web requests used ordinary unauthenticated reads. Early sandbox fetch and pip attempts failed on FETCH_HEAD permissions and DNS. Authorized retries succeeded.

```sh
git fetch --all --prune
git clone --mirror --no-hardlinks . /tmp/opi_audit/mirror.git
git clone --no-hardlinks --single-branch --branch phase-34-integration . /tmp/opi_audit/checkout
python3.11 -m venv /tmp/opi_audit/project311
/tmp/opi_audit/project311/bin/python -m pip install --require-hashes -r requirements.lock
python3.11 -m venv /tmp/opi_audit/tools311
# Tools in the separate venv
pip install ruff mypy bandit pip-audit pytest-cov actionlint-py
ruff check --output-format json opi scripts app catalyst model tests
mypy --follow-imports=silent --ignore-missing-imports --explicit-package-bases opi scripts app catalyst model tests
bandit -r opi scripts app catalyst model tests -f json
pip-audit --disable-pip --no-deps --require-hashes -r requirements.lock
actionlint
gitleaks git --redact=100 --log-opts=--all
python -m pytest -q
python -m pytest -o addopts= -p no:randomly -q --cov=opi --cov=scripts --cov=app
python scripts/forward_mae.py
```

Run one: 826 passed, 29 warnings in 92.79s. Run two: 826 passed, 29 warnings in 82.88s, 63% coverage. Second run exposed the separate tools venv via PYTHONPATH for coverage. Python 3.11.18, pip check clean. actionlint exited 0. Selected closure tests: 26 passed. Gitleaks: two redacted fixture hits. Public advisory check: four affected packages.

The analysis programs below give the exact queries, input paths, seeds and calculations. Run them from a git archive extracted into /tmp/opi_audit/tree with PYTHONPATH=. and OMP_NUM_THREADS=1. The public table was downloaded from the link in 03 to ../public.html. Additional read-only inspection used rg, git show, git log, nl, sed, cmp, git status and git check-ignore.

## branches

```python
import ast, collections, functools, os, re, subprocess
from pathlib import Path
M='/tmp/opi_audit/mirror.git'
W=Path('/Users/istakahamed06/Documents/OPI')
def git(*args, check=True):
    return subprocess.run(['git','--git-dir='+M,*args],capture_output=True,check=check,text=True,errors='replace')
def out(*args): return git(*args).stdout.strip()
main='refs/remotes/origin/main'
refs=out('for-each-ref','--format=%(refname)%09%(objectname)%09%(authordate:iso-strict)%09%(authorname)%09%(symref)','refs/heads','refs/remotes').splitlines()
print('# Branch inventory\n\nCompared with `origin/main` at `'+out('rev-parse',main)+'`. Author dates include original offsets. The merge simulation writes only to a disposable mirror.\n\n| Ref | Head | Author date | Author | Ahead | Behind | Ancestor | Merge simulation |\n|---|---|---|---|---:|---:|---|---|')
details=[]
@functools.lru_cache(maxsize=None)
def functions(ref,path):
    p=git('show',f'{ref}:{path}',check=False)
    if p.returncode: return {}
    try: return {n.name:ast.dump(n) for n in ast.parse(p.stdout).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
    except SyntaxError: return {}
for entry in refs:
    ref,head,dt,author,*symbol=entry.split('\t')
    behind,ahead=out('rev-list','--left-right','--count',main+'...'+ref).split()
    merged=git('merge-base','--is-ancestor',ref,main,check=False).returncode==0
    result='already included'
    if not merged:
        merge=git('merge-tree','--write-tree','--name-only',main,ref,check=False)
        conflict=[s for s in merge.stdout.splitlines() if s.startswith('CONFLICT')]
        result={0:'clean',1:'conflicts'}.get(merge.returncode,'error '+str(merge.returncode))
        base=out('merge-base',main,ref)
        paths=out('diff','--name-only',base,ref).splitlines()
        groups=collections.defaultdict(list)
        for p in paths:
            head_dir=p.split('/')[0]
            key='Code' if head_dir in {'opi','scripts','app','catalyst','tests','.github'} or (head_dir=='model' and p.endswith('.py')) else 'Data and artifacts' if head_dir in {'data','predictions','model'} else 'Documentation and other'
            groups[key].append(p)
        changed=[]; risky=[]; secret_refs=[]
        for p in paths:
            if p.endswith('.py'):
                a,b=functions(ref,p),functions(main,p)
                d=[n for n in sorted(a.keys() & b.keys()) if a[n]!=b[n]]
                if d: changed.append(f'{p} → '+', '.join(d))
            if p.startswith('.github/workflows/') or p=='model/registry.json' or p.startswith('data/') or p.startswith('predictions/') or p.startswith('model/'):
                risky.append(p)
            if p.startswith(('.github/','opi/','scripts/','catalyst/','app/')) and not p.endswith(('.html','.csv')):
                diff=out('diff','--unified=0',base,ref,'--',p)
                if any(re.search(r'\b(?:secrets\.[A-Z_]+|[A-Z][A-Z_]+_(?:TOKEN|KEY|SECRET|CHAT_ID))\b',l) for l in diff.splitlines() if l.startswith('+') and not l.startswith('+++')): secret_refs.append(p)
        details.append(f'## {ref}\n\nMerge base `{base}`. Simulation **{result}**.\n'+('\n'+'\n'.join('- '+s.replace('|','\\|') for s in conflict)+'\n' if conflict else '')+'\n```text\n'+out('diff','--stat',base,ref)+'\n```\n\n'+'\n\n'.join(k+'\n\n'+'\n'.join('- `'+p+'`' for p in v) for k,v in groups.items())+'\n\nChanged top-level functions also defined on main\n\n'+ ('\n'.join('- '+s for s in changed) or 'None identified.')+'\n\nWorkflow, registry or data review paths\n\n'+(' '.join('`'+p+'`' for p in risky) or 'None.')+'\n\nAdded secret references in '+(' '.join('`'+p+'`' for p in secret_refs) or 'no scanned code files')+'.\n')
    print(f'| `{ref}` | `{head}` | {dt} | {author.replace("|", " ")} | {ahead} | {behind} | {"yes" if merged else "no"} | {result} |')
print('\n'+'\n'.join(details))
print('\n## Large and binary objects\n\nTop 25 reachable blobs by uncompressed size.\n\n```text')
rev=subprocess.Popen(['git','--git-dir='+M,'rev-list','--objects','--all'],stdout=subprocess.PIPE)
objects=subprocess.check_output(['git','--git-dir='+M,'cat-file','--batch-check=%(objecttype) %(objectname) %(objectsize) %(rest)'],stdin=rev.stdout,text=True)
rev.stdout.close(); rev.wait()
blobs=sorted([(int(n),p) for line in objects.splitlines() if line.startswith('blob ') for _,_,n,p in [line.split(' ',3)]],reverse=True)
for size,path in blobs[:25]: print(size,path)
print('```\n\nReachable unexpected artifact names by suffix or component\n\n```text')
for p in sorted({p for _,p in blobs if re.search(r'(\.joblib$|\.zip$|\.DS_Store$|(^|/)\.venv[^/]*|__pycache__|\.pdf$|(^|/)\.env(?:\.|$))',p)}): print(p)
print('```\n\nIgnored working-tree samples\n\n```text')
print(subprocess.run(['git','-C',str(W),'check-ignore','-v','.DS_Store','.venv311/bin/python','opi/__pycache__/x.py','test.joblib','files.zip','.pytest_cache/v'],text=True,capture_output=True).stdout.rstrip())
print('```')
```

## history

```python
from pathlib import Path
import subprocess as sp,re,json,collections
repo='/Users/istakahamed06/Documents/OPI'
def git(*args):return sp.run(['git','-C',repo,*args],capture_output=True,text=True,errors='replace')
pat=r'(gh[pousr]_[[:alnum:]]{30,}|github_pat_[[:alnum:]_]{60,}|AIza[[:alnum:]_-]{35}|[0-9]{8,12}:[[:alnum:]_-]{30,}|-----BEGIN (RSA |OPENSSH |EC )?PRIVATE KEY-----|https?://[^ /:@]+:[^ /@]+@|CHAT_ID[[:space:]]*=[[:space:]]*["\x27]?-?[0-9]{6,})'
commits=git('rev-list','--all').stdout.split(); found={}
for i in range(0,len(commits),15):
 p=git('grep','--threads=2','-I','-l','-E',pat,*commits[i:i+15],'--')
 if p.returncode not in (0,1):raise RuntimeError(p.stderr[:160])
 for line in p.stdout.splitlines():
  sha,path=line.split(':',1);found.setdefault(path,[]).append(sha)
print('Pattern scan across',len(commits),'reachable revisions. Paths below show a revision containing each pattern and the revision count, including inherited copies. Pattern-only candidates require local review. No values are retained.\n')
for k,v in sorted(found.items()): print('-',k,v[-1],len(v),'revisions')
```

## datacheck

```python
import pandas as pd,numpy as np,json,re,csv,hashlib,subprocess
from pathlib import Path
from decimal import Decimal as D
from bs4 import BeautifulSoup
from scripts.promote_forward_rows import _resolve_and_validate_manifest
from scripts.apply_master_price_corrections import compute_listing_gain_pct,compute_label_good
from opi.discover import normalize_company_name as norm
def table(d):
 print('\n| '+' | '.join(map(str,d.columns))+' |\n|'+'---|'*len(d.columns))
 for r in d.itertuples(index=False,name=None): print('| '+' | '.join(str(v).replace('|','/').replace('\n',' ') for v in r)+' |')
m=pd.read_csv('data/ipo_master.csv');h=pd.read_csv('data/ipo_holdout_test.csv',usecols=['company','listing_date']);f=pd.read_csv('predictions/prediction_log.csv');key=['company','listing_date']
print('# Master, holdout and ledgers\n\nZero-based master indices. Schema, missingness and distribution by cohort follow. Numeric medians exclude missing values.');stats=pd.DataFrame({'dtype':m.dtypes.astype(str),'missing':m.isna().sum(),'legacy median':m.iloc[:731].median(numeric_only=True),'later median':m.iloc[731:].median(numeric_only=True)});table(stats.round(3).fillna('').rename_axis('column').reset_index())
print('\nClass balance',m.groupby(m.index>=731).label_good.agg(['count','sum','mean']).to_string());print('\nExact duplicates',m.duplicated(key).sum(),'repeated normalized names',m.company.map(norm)[m.company.map(norm).duplicated(False)].tolist(),'future',sum(m.listing_date>'2026-12-02'),'backward listing-date steps',m.index[m.listing_date<m.listing_date.shift()].tolist());print('Negative sizes',sum(m.issue_size_cr<0),'negative subscription cells',(m.filter(regex='^sub_')<0).sum().sum(),'maximum subscription multiples',m.filter(regex='^sub_').max().to_dict(), 'rows later than holdout end',sum(m.listing_date>h.listing_date.max()))
print('\nMaster keys shared with holdout',len(m.merge(h,on=key)),'shared normalized names',len(set(m.company.map(norm))&set(h.company.map(norm))),'shared trading dates',len(set(m.listing_date)&set(h.listing_date)), 'holdout range',h.listing_date.min(),h.listing_date.max(),'. Of the 149 keys, 74 occur in ipo_val.csv and 75 in ipo_phase4_test_used.csv. The registry training end is 2025-05-28. Historical probability calibration in scripts/phase4_train_evaluate.py:276 used validation outcomes.')
mism=[]; checks=[]
for i,r in m.iterrows():
 gain=compute_listing_gain_pct(D(str(r.listing_price)),D(str(r.issue_price)));label=compute_label_good(gain)
 if gain!=D(str(r.listing_gain_pct)) or label!=r.label_good:mism.append([i,r.company,r.listing_gain_pct,gain,r.label_good,label])
 if i>=731:
  ok,why,md=_resolve_and_validate_manifest(r,Path.cwd()); checks.append([i,r.company,r.listing_date,r.listing_price,round(md['official_opening_price'],2) if md else '',why])
print('\n### Price and label discrepancies');table(pd.DataFrame(mism,columns=['Index','IPO','Stored gain','Calculated gain','Stored label','Calculated label']));print('\n### Every post-legacy row');table(pd.DataFrame(checks,columns=['Index','IPO','Listing date','Master open','Evidence open','Strict validation']))
print('\n### Ledger reconciliation')
for p,cols in [('predictions/prediction_log.csv',key),('predictions/outcome_corrections.csv',key+['field']),('data/master_corrections.csv',key+['column']),('data/promotions.csv',key),('predictions/alerts_sent.csv',['company','close_date','alert_type']),('predictions/preview_log.csv',key),('predictions/run_log.csv',['timestamp','run_id','action','company','status','details'])]:
 d=pd.read_csv(p); widths=[len(row) for row in csv.reader(open(p))];orph=len(d.merge(f[key].drop_duplicates(),on=key,how='left',indicator=True).query('_merge=="left_only"')) if set(key)<=set(d.columns) else 'event stream';print(f'\n- {p}, {len(d)} rows, field counts {sorted(set(widths))}, duplicate keys {d.duplicated(cols).sum()}, rows without exact logged IPO/date {orph}. Columns: '+', '.join(d.columns))
print('\nRaw gain disagreement: Paras Healthcare, log +4.04%, correction and master +3.90%, legacy master open 720.03 versus corrected 720.00.');d=f.merge(m[key+['listing_gain_pct']],on=key);print('All other raw numerical mismatches:',d.loc[d.actual_gain_pct.notna()&(abs(d.actual_gain_pct-d.listing_gain_pct)>.000001),['company','actual_gain_pct','listing_gain_pct']].to_dict('records'))
table(f[['company','scored_at','listing_date','status']].assign(before=f.scored_at.str[:10]<f.listing_date))
print('\n### Independently fetched listing data\n\nDirect comparison with the public monthly Mainboard performance table, accessed 2 December 2026. Exchange selection can differ. Entries compare date, offer and opening price. The sample includes the latest 15 and historical matches spread over the available period. [Public listing table](https://www.ipoplatform.com/ipo-reports/monthly-mainboard-ipo-performance-report/)')
web={}; clean=lambda s:re.sub('[^a-z0-9]','',norm(s).replace('&','and'))
for tr in BeautifulSoup(Path('../public.html').read_bytes(),'html.parser').select('tr'):
 cells=[e.get_text(' ',strip=True) for e in tr.select('td')]
 if len(cells)==7:
  try: web[(clean(cells[0]),pd.to_datetime(cells[1],format='%d %b %Y').date().isoformat())]=(float(cells[4].replace(',','')),float(cells[5].split()[0].replace(',','')))
  except (TypeError,ValueError,IndexError):pass
matches=[i for i,r in m.iloc[:-15].iterrows() if (clean(r.company),r.listing_date) in web];sel=[matches[i] for i in np.linspace(0,len(matches)-1,20,dtype=int)] if matches else [];out=[]
for i in sel+list(range(len(m)-15,len(m))):
 r=m.iloc[i];v=web.get((clean(r.company),r.listing_date));out.append([i,r.company,r.listing_date,r.issue_price,r.listing_price,*((v[0],v[1],'match' if v==(r.issue_price,r.listing_price) else 'differs') if v else ('','','no exact match'))])
table(pd.DataFrame(out,columns=['Index','IPO','Date','Offer','Open','External offer','External open','Result']))
print('\n### Snapshot inventory\n\nFor recognized JSON hash/path pairs, compared raw bytes and Git modification dates. Unpaired standalone captures are counted by directory.')
root=Path('data/evidence'); used=set(); lines=[]
for path in sorted(root.rglob('*.json')):
 try: md=json.loads(path.read_bytes())
 except ValueError:continue
 if not isinstance(md,dict):continue
 sha=md.get('snapshot_sha256') or md.get('raw_sha256');name=md.get('snapshot_path') or md.get('snapshot_file') or md.get('raw_file')
 if not isinstance(name,str) or not sha:continue
 target=Path(name);target=target if target.exists() else path.parent/target.name;used.update([path,target]);raw=target.read_bytes() if target.is_file() else b'';sha256=lambda v:hashlib.sha256(v).hexdigest();gitdate=lambda f: subprocess.check_output(['git','-C','/Users/istakahamed06/Documents/OPI','log','-1','--format=%ct','HEAD','--',str(f)],text=True).strip()
 lines.append([path.name,target.name,'match' if sha256(raw)==sha else 'CRLF matches' if sha256(raw.replace(b'\n',b'\r\n'))==sha else 'missing/mismatch',gitdate(target)>gitdate(path)])
table(pd.DataFrame(lines,columns=['Metadata','Snapshot','Digest','Later snapshot commit']))
for sub in sorted(root.iterdir()):print('\n-',sub.name,':',sum(p.is_file() and p not in used for p in sub.rglob('*')),'outside this single-pair schema.')
```

## nse

```python
import concurrent.futures,datetime,zipfile,io,csv,urllib.request,re,difflib
from pathlib import Path
symbols=['JSWENERGY','RAMKY','PGEL','MANPASAND','ENDURANCE','PRATAP','HDFCAMC','BURGERKING','PARADEEP','USK','PLAZACABLE','RASHI','BANSALWIRE','NTPCGREEN']
mapping=dict(zip([0,44,97,132,167,197,229,268,346,376,409,440,472,509],symbols))
m=list(csv.DictReader(open('data/ipo_master.csv')))
ids=[int(v) for v in re.findall(r'^\| (\d+) \|[^\n]+\| (?:match|differs|no exact match) \|$',Path('../report/03_data_findings.md').read_text(),re.M)]
def run(i):
 r=m[i];d=datetime.date.fromisoformat(r['listing_date']); old=d<datetime.date(2024,7,8);path=d.strftime('historical/EQUITIES/%Y/%b/cm%d%b%Ybhav.csv.zip') if old else d.strftime('cm/BhavCopy_NSE_CM_0_0_0_%Y%m%d_F_0000.csv.zip')
 if old:path=re.sub(r'[A-Z][a-z]{2}',lambda x:x[0].upper(),path)
 url='https://archives.nseindia.com/content/'+path
 try:
  resp=urllib.request.urlopen(url,timeout=6); z=zipfile.ZipFile(io.BytesIO(resp.read())); data=list(csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]),encoding='utf-8-sig'))); sym=mapping.get(i,'')
  clean=lambda s:re.sub('[^a-z0-9]','',s.lower().replace('limited','').replace('ltd',''))
  rows=[v for v in data if (v.get('SERIES') or v.get('SctySrs'))=='EQ' and ((sym and (v.get('SYMBOL') or v.get('TckrSymb'))==sym) or (v.get('FinInstrmNm') and clean(r['company'])==clean(v['FinInstrmNm'])))]
  price=(rows[0].get('OPEN') or rows[0].get('OpnPric')) if len(rows)==1 else 'identity unresolved'
 except Exception as e:price=type(e).__name__+' '+str(getattr(e,'code',''))
 return f'| {r["company"]} | {r["listing_price"]} | {price} | [NSE archive]({url}) |'
with concurrent.futures.ThreadPoolExecutor(5) as pool:
 print('| IPO | Master | Exchange open or retrieval result | Source |\n|---|---:|---|---|');print('\n'.join(pool.map(run,ids)))
```

## modelcheck

```python
from pathlib import Path
import json,sys
import numpy as np,pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.inspection import permutation_importance
from opi.score import load_champion_model,verified_joblib_load
from scripts.retrain_challenger import _fit_challenger_bundle
from model.train import prep
from scripts.promote_forward_rows import validate_evidence
from opi.outcomes import effective_outcome
rng=np.random.default_rng(3412)
def metrics(y,p,q):
 e=p-y; a=y>10; b=q>=.5; tp=(a&b).sum(); return np.array([abs(e).mean(),np.median(abs(e)),np.mean(e**2)**.5,e.mean(),np.mean((y>0)==(p>0)),np.mean(a==b),tp/max(1,b.sum()),tp/max(1,a.sum()),2*tp/max(1,a.sum()+b.sum()),roc_auc_score(a,q) if a.min()!=a.max() else np.nan,np.mean((a-q)**2)])
def summarize(y,p,q):
 point=metrics(y,p,q); idx=rng.integers(len(y),size=(1000,len(y))); ci=np.nanquantile([metrics(y[i],p[i],q[i]) for i in idx],[.025,.975],axis=0)
 for k,v,l,h in zip('MAE MedianAE RMSE Bias Direction Accuracy Precision Recall F1 ROC-AUC Brier'.split(),point,*ci):print(f'| {k} | {v:.4f} | {l:.4f}–{h:.4f} |')
def evalset(b,d):
 X,_=prep(d,b['levels']); X=X[b['features']]; return X,b['reg'].predict(X),(b.get('cal_clf') or b['clf']).predict_proba(X)[:,1]
print('# Model accuracy\n\nIndependent chronological evaluation, 2 December 2026. Regression errors are percentage points. Direction means positive versus non-positive. The class event is gain above 10%. Intervals below are paired IPO-level percentile bootstrap estimates (1,000 draws, seed 3412). Correlated listing days may make these intervals optimistic.\n')
champ,ver,w=load_champion_model()
for k,v in json.load(open('model/registry.json'))['models'].items():
 path=Path(v['artifact_path']); ok=path.exists() and isinstance(verified_joblib_load(path,v['sha256']),dict); print(f'- {k} ({v["role"]}), exists and loads with recorded hash: {ok}.')
print('\nChampion artifact metadata:',{k:str(v) for k,v in champ.items() if 'date' in k or 'rows' in k},'\n')
m=pd.read_csv('data/ipo_master.csv',parse_dates=['listing_date']); train=m[m.listing_date<'2024-01-01']; val=m[(m.listing_date>='2024-01-01')&(m.listing_date<'2025-09-17')]; b=_fit_challenger_bundle(train); X,p,q=evalset(b,val); y=val.listing_gain_pct.to_numpy()
print(f'## Out-of-time rebuild\n\nTraining and calibration pool {len(train)} through 2023. The final chronological 20% calibrates probabilities and interval width. Validation uses {len(y)} later master rows ending before the first frozen holdout listing. Models use the unchanged challenger recipe. Metrics and baselines are computed independently.\n\n| Metric | Estimate | 95% interval |\n|---|---:|---:|');summarize(y,p,q)
print('\nBaseline comparison. Negative differences favor the model. The subscription rule predicts the training median gain above or below the training median total subscription.\n\n| Baseline | MAE | Model minus baseline | Paired 95% interval |\n|---|---:|---:|---|')
cut=train.sub_total.median(); bucket=train.sub_total>cut
for k,h in [('Mean',train.listing_gain_pct.mean()),('Median',train.listing_gain_pct.median()),('Subscription',np.where(val.sub_total>cut,train[bucket].listing_gain_pct.median(),train[~bucket].listing_gain_pct.median()))]:
 d=abs(p-y)-abs(h-y); lo,hi=np.quantile(rng.choice(d,(2000,len(d))).mean(axis=1),[.025,.975]); print(f'| {k} | {abs(h-y).mean():.3f} | {d.mean():.3f} | {lo:.3f} to {hi:.3f} |')
fit=train.sort_values('listing_date').iloc[:int(.8*len(train))]; print('\nFit-subset MAE',round(np.mean(abs(evalset(b,fit)[1]-fit.listing_gain_pct)),3))
imp=permutation_importance(b['reg'],X,y,n_repeats=5,random_state=34,scoring='neg_mean_absolute_error');print('\nValidation permutation importance (increase in MAE):',sorted(zip(X.columns,imp.importances_mean.round(2)),key=lambda t:-t[1])[:8])
print('\nRecent-average sensitivity, MAE with this raw feature masked and dependent features rebuilt:',round(np.mean(abs(evalset(b,val.assign(recent_ipo_avg_gain=np.nan))[1]-y)),3))
print('\nReliability by probability quintile (n, mean probability, observed fraction above 10%)\n');print(pd.DataFrame({'p':q,'a':y>10}).groupby(pd.qcut(q,5,duplicates='drop'),observed=True).agg({'p':['size','mean'],'a':'mean'}).to_string())
print('\n## Prospective evidence\n')
f=pd.read_csv('predictions/prediction_log.csv'); rows=[]
for _,r in f[f.status.eq('FORWARD')].iterrows():
 ok,_=validate_evidence(r,Path.cwd()); act=effective_outcome(r)['actual_gain_pct']
 if ok and act is not None and r.scored_at[:10]<r.listing_date:
  center=r.gmp_pct_at_scoring if pd.notna(r.gmp_pct_at_scoring) else r.pred_gain_pct;rows.append((act,r.pred_gain_pct,abs(act-center)<=w))
a,p,c=np.array(rows).T;print(f'Strict n={len(a)}, MAE={abs(p-a).mean():.4f}, bias={(p-a).mean():.4f}, direction={np.mean((p>0)==(a>0)):.2%}. Reconstructed issue-time interval using GMP where observed and ±{w}: {c.mean():.2%}. Bounds were not stored per prediction. Published forward n=13, MAE=5.2962 includes the grandfathered Paras outcome. Nine price corrections changed no recorded targets. Only 12 strict examples exist, below the challenger minimum. A verified-only challenger comparison cannot support a general performance estimate.')
print('\n## Final frozen holdout\n')
hold=pd.read_csv('data/ipo_holdout_test.csv'); X,p,q=evalset(champ,hold); y=hold.listing_gain_pct.to_numpy();center=hold.gmp_pct.fillna(pd.Series(p));print(f'{len(y)} rows. Production interval coverage {np.mean(abs(center-y)<=w):.2%} versus nominal 80%. README line 24 quotes 91.2% for a Phase 7 static cohort and 87.94% for a rolling protocol. Those protocols have different populations.\n\n| Metric | Estimate | 95% interval |\n|---|---:|---:|');summarize(y,p,q)
```

## loop

```python
import tempfile,json,os
from pathlib import Path
from unittest.mock import patch
import pandas as pd
import opi.log as log,opi.actuals as ac
from opi.score import score_ipo
from scripts.promote_forward_rows import promote_forward_rows,MASTER_COLUMNS
from scripts.retrain_challenger import _fit_challenger_bundle
root=Path(tempfile.mkdtemp(dir='/tmp/opi_audit')).resolve(); path=root/'predictions/prediction_log.csv';master=root/'data/ipo_master.csv'; master.parent.mkdir()
sample=pd.read_csv('data/ipo_master.csv').iloc[:433].copy();sample['company']=['Fixture '+str(i) for i in range(len(sample))];sample.to_csv(master,index=False)
feat=sample.iloc[0].to_dict();feat.update(company='Test Co',issue_size_cr=400,issue_price=100,lot_size=50);feat={k:v for k,v in feat.items() if pd.notna(v) and k not in ('listing_price','label_good','listing_gain_pct','notes','source_urls')};score=score_ipo(feat);date='2026-11-25';company='Test Co';html=b'<html><p>Test Co Ltd</p><p>Open Price 125.50</p><p>Date 25-Nov-2026</p></html>';url='https://www.nseindia.com/market-data/listing/test-co'
with patch.object(ac,'ROOT_DIR',root),patch.object(log,'ROOT_DIR',root),patch.object(ac,'_fetch_exchange_page',return_value=(url,html,'text/html')):
 log.append_prediction_log(company,'2026-11-18','2026-11-21',date,feat,score['predicted_gain_pct'],score['prob_gt10'],None,model_version=score['model_version'],log_path=path,_fixture_clock=lambda:'2026-11-22T19:00:00+05:30')
 print('Captured',score['predicted_gain_pct']);out=ac.record_actual_from_exchange(company=company,source_url=url,listing_price=125.5,page_date=date,company_quote='Test Co Ltd',price_quote='Open Price 125.50',log_path=path);print('Verified actual',out['computed_listing_gain_pct'])
 for _ in range(2): promote_forward_rows(True,path,master,root/'data/promotions.csv',root)
 d=pd.read_csv(master,parse_dates=['listing_date']);print('Promoted copies',sum(d.company==company));b=_fit_challenger_bundle(d);print('In-memory challenger training pool',b['train_rows'],'last date',b['train_max_date'])
```

## alertscheck

```python
import pandas as pd, json,threading,tempfile,concurrent.futures,urllib.error,io
from pathlib import Path
from unittest.mock import patch,MagicMock
import opi.notify as n,opi.stage_listing as stage
root=Path(tempfile.mkdtemp(dir='/tmp/opi_audit')).resolve(); csv=root/'alerts.csv';path=root/'log.csv';company='Test & _ * < IPO'
pd.DataFrame([dict(company=company,listing_date='2026-11-24',close_date='2026-11-19',status='FORWARD',actual_gain_pct=20,pred_gain_pct=15,features_snapshot_json=json.dumps(dict(issue_price=100,lot_size=5)))]).to_csv(path,index=False)
def run():return stage.run_listing_stage('2026-11-24',alerts_csv=csv,prediction_log_path=path,preview_log_path=root/'none',run_log_path=root/'run')
stage.ensure_alerts_file = None if False else getattr(stage,'ensure_alerts_file',None)
from opi.alert_state import ensure_alerts_file
ensure_alerts_file(csv);bar=threading.Barrier(2);messages=[]
def accept(msg,**kwargs):messages.append(msg);bar.wait(4);return True
with patch.object(stage,'ROOT_DIR',root),patch.object(stage,'send_telegram',side_effect=accept):
 with concurrent.futures.ThreadPoolExecutor(2) as ex:list(ex.map(lambda i:run(),range(2)))
 print('Mock listing sends with no evidence:',len(messages),'later sequential rerun:',len(run()),'ledger rows:',len(pd.read_csv(csv)),'message claimed verified:', 'Official Exchange Listing Verified' in messages[0])
sleeps=[];bodies=[];resp=MagicMock();resp.__enter__.return_value.read.return_value=b'{"ok":true}';err=urllib.error.HTTPError('https://example.invalid',429,'rate',{},io.BytesIO(b'{"parameters":{"retry_after":3}}'))
with patch.object(n.urllib.request,'urlopen',side_effect=[err,resp,resp]) as transport:
 ok=n.send_telegram(company+'x'*6000,token='fixture',chat_id='fixture',sleep_fn=sleeps.append)
 for call in transport.call_args_list:bodies.append(json.loads(call.args[0].data))
 print('Mock 429 then successful split:',ok,'wait',sleeps,'chunk lengths',[len(b['text']) for b in bodies],'plain text',all('parse_mode' not in b for b in bodies),'special chars preserved',company in bodies[0]['text'],'timeouts',[c.kwargs['timeout'] for c in transport.call_args_list])
```

## closures

```python
import re,subprocess as s,ast
from pathlib import Path
repo='/Users/istakahamed06/Documents/OPI'
rows=[]
for line in Path('DEFECTS.md').read_text().splitlines():
 if '| FIXED |' not in line: continue
 id=re.search(r'D-(\d+)',line)
 if not id or int(id[1]) not in {1,2,142,151,152,*range(153,174)}:continue
 match=re.search(r'(tests/[\w.]+\.py)::(test_\w+)',line)
 if not match:continue
 file,test=match.groups(); commits=re.findall(r'`([a-f\d]{7,12})`',line)
 if not commits:commits=s.check_output(['git','-C',repo,'log','--format=%h','-1','-S','def '+test,'--',file],text=True).split()
 evidence=[]
 for c in commits:
  p=s.run(['git','-C',repo,'show','--format=%h %s','--stat',c],capture_output=True,text=True)
  if not p.returncode:evidence.append(p.stdout.splitlines()[0])
 nodes=[n for n in ast.walk(ast.parse(Path(file).read_text())) if isinstance(n,ast.FunctionDef) and n.name==test];checks=' / '.join(ast.unparse(n.test)[:140] for node in nodes for n in ast.walk(node) if isinstance(n,ast.Assert))
 rows.append((id[0],file+'::'+test,', '.join(evidence),checks))
Path('../logs/closure-tests').write_text('\n'.join(r[1] for r in rows))
for id,node,commit,check in rows:print(f'- **{id}** — `{node}`. {commit}. Assertion inspected: `{check[:175] or "exception or delegated check"}`.')
```


## Extended exchange and source index checks

The extended NSE call used the nse program above with ids = list(range(475,710,5)). It yielded 24 additional unique exchange opens. The precise source index generation follows.

```python
from pathlib import Path
import collections, json, ast,re,subprocess,datetime
R=Path('../report');L=Path('../logs')
def add(file,s):
 with (R/file).open('a') as out:out.write(s)
# Enumerate calls by syntax and origin of URL. Avoid any source text or credentials.
net=collections.defaultdict(list);writers=collections.defaultdict(list)
for root in ['opi','scripts','app','catalyst','model']:
 for p in sorted(Path(root).rglob('*.py')):
  t=ast.parse(p.read_text())
  for n in ast.walk(t):
   if not isinstance(n,ast.Call):continue
   target=ast.unparse(n.func)
   if target in ('guarded_get','guarded_post','requests.get','requests.post','requests.request','urllib.request.urlopen','urlopen','yf.download','yf.Ticker','yfinance.Ticker','joblib.load','eval','exec','yaml.load') or target.startswith('subprocess.'):
    arg=n.args[0] if n.args else None
    src=(arg.id if isinstance(arg,ast.Name) else 'literal' if isinstance(arg,ast.Constant) else type(arg).__name__)
    net[str(p)].append(f'{n.lineno} {target}({src})')
   if target.endswith(('.write_bytes','.write_text','.to_csv')) or 'write_immutable' in target or 'write_manifest_revision' in target:
    writers[str(p)].append(f'{n.lineno} {target}')
add('02_code_findings.md','\n## Network and process entry points\n\nFirst-argument names identify the input to each call. Literal arguments are suppressed. Collectors consume fixed indexes, discovered links, LLM-grounded evidence URLs and symbol-derived quote URLs. All guarded collectors share the redirect/transport limitation in OPI-13. Telegram and Catalyst use fixed provider destinations. verify_pages uses a repository Pages URL. yfinance is a distinct SDK trust boundary. Subprocess argument-vector sites include repository checks, watchdog queries and CI Git operations.\n\n'+'\n'.join('- '+p+' — '+', '.join(c) for p,c in net.items())+'\n\n## Write paths\n\nSyntactic inventory of CSV, direct path writes and evidence helpers. The frozen-holdout writer in model/train.py is reachable from CI model regeneration. Fixed output locations and closures on temporary fixture paths require caller context.\n\n'+'\n'.join('- '+p+' — '+', '.join(c) for p,c in writers.items())+'\n')
add('02_code_findings.md','\n## Live-count test review\n\nThe exactly-13 assertion in tests/test_model_versioning.py:54 applies to backfilled rows. Daily appends use backfilled=False. tests/test_forward_mae.py:112 anchors the first 13 chronological observations. tests/test_challenger_evaluation.py:244 asserts 149 excluded holdout entries. Those counts describe frozen subsets, and ordinary daily appends alone need not break them. D-168’s link-only assertion is limited evidence for configuration parity. The concurrent delivery simulation and missing-manifest send both reproduced behavior absent from the passing suite.\n')
for name in ['ruff','bandit']:
 d=json.loads((L/(name+'.json')).read_text());d=d if name=='ruff' else d['results']
 groups=collections.defaultdict(list)
 for hit in d:
  loc=hit['filename'].split('checkout/')[-1].removeprefix('./')
  groups[(hit.get('code') if name=='ruff' else hit['test_id'],loc)].append(hit['location']['row'] if name=='ruff' else hit['line_number'])
 add('02_code_findings.md','\n### '+name+' location index\n\nGrouped source locations for reproducing the rule-level triage above. Counts include repeated diagnostics at the same location.\n\n'+'\n'.join(f'- {rule}, {path} — '+', '.join(map(str,sorted(set(lines)))) for (rule,path),lines in sorted(groups.items()))+'\n')
```
