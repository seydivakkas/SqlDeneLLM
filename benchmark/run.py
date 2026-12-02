"""Oracle gate and real model benchmark. Never silently substitute a fake model."""
import argparse
import json
import time
from pathlib import Path
from .data_factory import generate as fixtures, load, export, SEEDS
from .cases import cases, expected
from .robustness import variants
from .diagnostics import category
from sqldene.runtime import live_catalog, generate, execute
from sqldene.rag import Hybrid, retrieve
from sqldene.evaluate import normalize

def equal(case,a,b):
    if case['kind'].startswith('top_'):
        return len(a)==len(b) and all(normalize([x])==normalize([y]) for x,y in zip(a,b))
    return normalize(a)==normalize(b)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--mode',choices=['oracle','base','rag','memo'],required=True)
    p.add_argument('--scope',choices=['smoke','full','robust'],default='full')
    p.add_argument('--seed',type=int,choices=SEEDS)
    args=p.parse_args()
    output=Path('outputs/benchmark'); output.mkdir(parents=True,exist_ok=True)
    chosen=cases()
    if args.scope=='smoke': chosen=[x for x in chosen if x['id'] in ('Q001','Q016','Q031')]
    if args.scope=='robust': chosen=variants(chosen)
    records=[]; hybrid=Hybrid() if args.mode in ('rag','memo') else None
    for seed in ([args.seed] if args.seed else SEEDS):
        rows=fixtures(seed); load(rows); export(rows,output/f'seed_{seed}')
        data=live_catalog()
        for name,rr in rows.items():
            _,actual=execute(f'SELECT COUNT(*) FROM lab.{name}',data['tables'])
            assert actual==[(len(rr),)],(seed,name,actual)
        assert set(data['tables'])==set(rows)
        assert len(data['edges'])==3
        for case in chosen:
            rec={'seed':seed,'id':case['id'],'question':case['question'],'status':'ORACLE_ERROR'}
            start=time.perf_counter(); stage='oracle'
            try:
                gold=expected(case,rows)
                _,ref=execute(case['sql'],data['tables'])
                rec.update(expected=gold,reference_sql=case['sql'],reference_result=ref)
                if not equal(case,gold,ref): raise AssertionError('Independent Python oracle disagrees with PostgreSQL.')
                rec['status']='PASS' if args.mode=='oracle' else 'FAIL'
                if args.mode!='oracle':
                    stage='retrieval'
                    ctx=retrieve(case['question'],data,hybrid,args.mode)
                    rec['source_id']=case.get('source_id',case['id'])
                    rec['schema_recall']=len(set(case['tables']) & set(ctx['schema']))/len(case['tables'])
                    stage='generation'
                    sql,ctx=generate(case['question'],ctx,args.mode)
                    rec.update(sql=sql,context=ctx)
                    stage='execution'
                    _,actual=execute(sql,data['tables'])
                    rec.update(actual=actual,status='PASS' if equal(case,gold,actual) else 'FAIL')
                    if rec['status']=='FAIL': rec['category']='result_mismatch'
            except Exception as e:
                rec.update(error=str(e),category=category(stage,e))
                print('ERROR',seed,case['id'],stage,repr(e),flush=True)
            rec['seconds']=round(time.perf_counter()-start,3)
            records.append(rec); print(seed,case['id'],rec['status'],flush=True)
        if args.mode=='oracle':
            # Negative controls: same executable path, deliberately incorrect business logic.
            target=next(c for c in cases() if c['id']=='Q016')
            for label,sql in [('missing_status',target['sql'].replace("o.status='completed' AND ","")),('wrong_month',target['sql'].replace('2026-11-01','2026-10-01')),('wrong_metric',target['sql'].replace('i.net_amount','i.quantity'))]:
                try:
                    _,actual=execute(sql,data['tables'])
                    rejected=not equal(target,expected(target,rows),actual)
                    records.append({'seed':seed,'id':label,'status':'PASS' if rejected else 'FAIL','negative_control':True})
                except Exception as e: records.append({'seed':seed,'id':label,'status':'FAIL','negative_control':True,'error':str(e)})
    main_records=[r for r in records if not r.get('negative_control')]
    oracle_errors=sum(r['status']=='ORACLE_ERROR' for r in main_records)
    passed=sum(r['status']=='PASS' for r in main_records)
    summary={'mode':args.mode,'scope':args.scope,'cases':len(main_records),'passed':passed,'oracle_errors':oracle_errors,'execution_accuracy':None if args.mode=='oracle' or oracle_errors else passed/len(main_records),'oracle_agreement':passed/len(main_records) if args.mode=='oracle' else None,'negative_controls_passed':sum(r.get('negative_control',False) and r['status']=='PASS' for r in records),'results':records}
    path=output/f'{args.mode}_{args.scope}_{args.seed or "all"}.json'
    path.write_text(json.dumps(summary,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    print(json.dumps({k:v for k,v in summary.items() if k!='results'},ensure_ascii=False))
    if oracle_errors or (args.mode=='oracle' and any(r['status']!='PASS' for r in records)): raise SystemExit(1)
    # Model runs report measured accuracy; failed questions are not CI infrastructure failures.
    if args.mode!='oracle' and not any('sql' in r for r in main_records): raise SystemExit('No real model SQL generated.')
if __name__=='__main__': main()
