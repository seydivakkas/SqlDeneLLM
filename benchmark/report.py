"""Generate evidence-only Markdown, JSON and SVG from downloaded CI artifacts."""
import json
import os
from collections import Counter
from pathlib import Path
from statistics import mean

def main():
    source=Path('collected'); out=Path('outputs/report'); out.mkdir(parents=True,exist_ok=True)
    records={}
    for path in source.rglob('*.json'):
        if path.name.startswith(('base_','rag_','memo_','oracle_')):
            d=json.loads(path.read_text(encoding='utf-8'))
            if 'mode' in d and 'cases' in d: records[(d['mode'],d['scope'])]=d
    lines=['# SqlDeneLLM — Deney sonuçları','','Yalnızca bu CI çalıştırmasından üretilen ölçümler. Eksik = NOT RUN / BLOCKED.','','| Mimari | Tam test (PASS/N) | EX | Türkçe varyant (PASS/N) | EX | Hata kategorileri |','|---|---:|---:|---:|---:|---|']
    vals={}
    for m in ('base','rag','memo'):
        def info(scope):
            d=records.get((m,scope))
            if not d or d.get('execution_accuracy') is None: return '—','—',None
            return f"{d['passed']}/{d['cases']}",f"{d['execution_accuracy']:.1%}",d['execution_accuracy']
        n,a,v=info('full'); nr,ar,vr=info('robust')
        errors=Counter(r.get('category','unclassified') for scope in ('full','robust') for r in records.get((m,scope),{}).get('results',[]) if r['status']!='PASS')
        lines.append(f"| {m} | {n} | {a} | {nr} | {ar} | {', '.join(f'{k}: {v}' for k,v in errors.items()) or '—'} |")
        vals[m]={'full':v,'robust':vr,'errors':dict(errors)}
    oracle=records.get(('oracle','full'))
    lines+=['',f"Oracle: {oracle['passed']}/{oracle['cases']}" if oracle else 'Oracle: NOT RUN / BLOCKED']
    qas=list(source.rglob('qa.json'))
    qa=json.loads(qas[0].read_text(encoding='utf-8')) if qas else None
    lines+=['',f"MeMo strict QA: {qa['test_accuracy']:.1%} (known {qa['known_accuracy']:.1%}; unknown {qa['unknown_accuracy']:.1%})" if qa else 'MeMo QA: NOT RUN / BLOCKED','', 'Strict QA uses unseen wording of known rules; it is not a test of new rule acquisition.']
    md='\n'.join(lines)+'\n'
    (out/'summary.md').write_text(md,encoding='utf-8')
    (out/'summary.json').write_text(json.dumps(vals,indent=2),encoding='utf-8')
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="720" height="330" viewBox="0 0 720 330"><rect width="720" height="330" fill="white"/><text x="24" y="29" font-size="20" font-family="sans-serif">Execution Accuracy — actual CI results</text>']
    for i,(mode,data) in enumerate(vals.items()):
        for j,key in enumerate(('full','robust')):
            y=58+i*80+j*29; v=data[key]
            svg.append(f'<text x="24" y="{y+15}" font-family="sans-serif" font-size="13">{mode} {key}</text>')
            if v is None: svg.append(f'<text x="150" y="{y+15}" font-family="sans-serif" font-size="13">NOT RUN / BLOCKED</text>')
            else:
                svg.append(f'<rect x="150" y="{y}" width="460" height="19" fill="#e4e7eb"/><rect x="150" y="{y}" width="{460*v}" height="19" fill="#2563a6"/><text x="620" y="{y+15}" font-size="13">{v:.1%}</text>')
    svg.append('</svg>'); (out/'accuracy.svg').write_text(''.join(svg),encoding='utf-8')
    print(md)
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as f: f.write(md)

if __name__=='__main__': main()
