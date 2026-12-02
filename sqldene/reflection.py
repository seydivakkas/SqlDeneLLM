import json
from .rag import ROOT, catalog


def main():
    # Human-authored, auditable seed pairs; not the full upstream synthesis pipeline.
    rules=catalog()['rules']; path=ROOT/'outputs'; path.mkdir(exist_ok=True)
    with (path/'reflection_train.jsonl').open('w',encoding='utf-8') as f:
        for r in rules:
            f.write(json.dumps({'rule_id':r['id'],'messages':[{'role':'user','content':r['question']},{'role':'assistant','content':r['answer']}]},ensure_ascii=False)+'\n')
    print('4 başlangıç QA çifti yazıldı. Model eğitilmedi.')

if __name__=='__main__': main()
