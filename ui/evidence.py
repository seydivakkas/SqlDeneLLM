"""Read evidence from one selected run; never synthesize success metrics."""
import json
from pathlib import Path

MODES=('oracle','base','rag','memo')
SCOPES=('full','smoke','robust')

def parse_report(raw):
    d=json.loads(raw)
    if not isinstance(d,dict) or d.get('mode') not in MODES or d.get('scope') not in SCOPES:
        raise ValueError('Benchmark JSON biçimi bekleniyor.')
    rows=d.get('results')
    if not isinstance(rows,list) or not all(isinstance(r,dict) and r.get('status') in ('PASS','FAIL','ORACLE_ERROR') for r in rows):
        raise ValueError('Geçersiz sonuç kayıtları.')
    main=[r for r in rows if not r.get('negative_control')]
    if not main or len(main)!=d.get('cases') or sum(r['status']=='PASS' for r in main)!=d.get('passed'):
        raise ValueError('Rapor sayımları tutarsız.')
    if sum(r['status']=='ORACLE_ERROR' for r in main)!=d.get('oracle_errors'):
        raise ValueError('Oracle hata sayısı tutarsız.')
    return d

def summary(d):
    rows=[r for r in d['results'] if not r.get('negative_control')]
    valid=not any(r['status']=='ORACLE_ERROR' for r in rows)
    n=len(rows); passed=sum(r['status']=='PASS' for r in rows)
    return {'mode':d['mode'],'scope':d['scope'],'passed':passed,'n':n,'accuracy':passed/n if valid else None}

def load_local():
    # One output directory only, not a recursive merge of CI runs.
    reports={}
    for p in sorted(Path('outputs/benchmark').glob('*_all.json')):
        d=parse_report(p.read_text(encoding='utf-8'))
        reports[(d['mode'],d['scope'])]=d
    return reports
