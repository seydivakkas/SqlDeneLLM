"""Evaluate learned memory without retrieval or reference answers in the model prompt."""
import json
import hashlib
import unicodedata
from pathlib import Path
from sqldene.memory import recall,ADAPTER
from sqldene.reflection import splits
from .cases import cases
from .robustness import variants

def norm(s):
    return ' '.join(unicodedata.normalize('NFKC',s).casefold().strip().rstrip('.').split())

def main():
    path=Path('outputs/memo'); path.mkdir(parents=True,exist_ok=True)
    adapter=ADAPTER/'adapter_model.safetensors'
    if not adapter.is_file(): raise RuntimeError('No trained adapter')
    sha=hashlib.sha256(adapter.read_bytes()).hexdigest()
    rows=[]
    for x in splits()['test']:
        q,a=[m['content'] for m in x['messages']]
        pred=recall(q)
        rows.append({'rule_id':x['rule_id'],'question':q,'expected':a,'actual':pred,'pass':norm(a)==norm(pred)})
        print(x['rule_id'],rows[-1]['pass'],flush=True)
    known=[r for r in rows if r['rule_id']!='UNKNOWN']
    unknown=[r for r in rows if r['rule_id']=='UNKNOWN']
    result={'adapter_sha256':sha,'metric':'strict_normalized_exact_match','known_accuracy':sum(r['pass'] for r in known)/len(known),'unknown_accuracy':sum(r['pass'] for r in unknown)/len(unknown),'test_accuracy':sum(r['pass'] for r in rows)/len(rows),'cases':len(rows),'results':rows}
    (path/'qa.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    # Precompute actual memory predictions, without supplying rule text or gold SQL.
    # Run in a separate process so Qwen SQL inference does not compete for memory.
    preds={}
    for c in cases()+variants(cases()):
        q=c['question']; preds[q]=recall(q); print('memo prediction',c['id'],flush=True)
    (path/'predictions.json').write_text(json.dumps({'adapter_sha256':sha,'predictions':preds},ensure_ascii=False,indent=2),encoding='utf-8')
    print('QA result',result['test_accuracy'],flush=True)

if __name__=='__main__': main()
