import argparse
import json
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path
from .rag import ROOT, Hybrid, retrieve
from .runtime import live_catalog, generate, execute


def normalize(rows):
    def val(x):
        if x is None: return ('null','')
        if isinstance(x,(int,float,Decimal)) and not isinstance(x,bool): return ('number',str(Decimal(str(x)).normalize()))
        return (type(x).__name__,str(x))
    return Counter(tuple(val(x) for x in row) for row in rows)


def main():
    p=argparse.ArgumentParser(); p.add_argument('--mode',choices=['base','rag','memo'],required=True); a=p.parse_args()
    data=live_catalog(); hybrid=None if a.mode=='base' else Hybrid()
    cases=json.loads((ROOT/'data/eval.json').read_text(encoding='utf-8')); results=[]
    for case in cases:
        start=time.perf_counter(); record={'id':case['id'],'pass':False}
        try:
            _,expected=execute(case['sql'],data['tables'])
            sql,ctx=generate(case['question'],retrieve(case['question'],data,hybrid,a.mode),a.mode)
            record['sql']=sql; record['context']=ctx
            _,actual=execute(sql,data['tables']); record['pass']=normalize(actual)==normalize(expected)
        except Exception as exc: record['error']=str(exc)
        record['seconds']=round(time.perf_counter()-start,3); results.append(record)
    output={'mode':a.mode,'execution_accuracy':sum(r['pass'] for r in results)/len(results),'cases':results,'note':'Sentetik PostgreSQL verisi, gerçek model çalışması; sıralama duyarsız sonuç karşılaştırması.'}
    path=ROOT/'outputs'; path.mkdir(exist_ok=True); (path/f'{a.mode}.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps(output,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
