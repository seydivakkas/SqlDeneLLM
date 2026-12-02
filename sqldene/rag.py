import json
import math
import os
import re
from collections import Counter, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def catalog():
    return json.loads((ROOT / 'data/catalog.json').read_text(encoding='utf-8'))


def tokens(text):
    text = text.translate(str.maketrans({'I': 'ı', 'İ': 'i'})).lower()
    text = text.translate(str.maketrans('çğıöşü', 'cgiosu'))
    return re.findall(r'\w+', text)


def grams(text):
    s = ' '.join(tokens(text))
    return Counter(s[i:i+3] for i in range(max(0, len(s)-2)))


def cosine(a, b):
    return sum(v*b.get(k, 0) for k,v in a.items()) / max(1, math.sqrt(sum(v*v for v in a.values())*sum(v*v for v in b.values())))


def bm25(query, texts):
    docs = [Counter(tokens(t)) for t in texts]
    n = len(docs)
    if not n: return []
    avg = sum(sum(d.values()) for d in docs)/n or 1
    scores = []
    for d in docs:
        score = 0.0
        for term in set(tokens(query)):
            df = sum(term in x for x in docs)
            f = d[term]
            score += math.log(1+(n-df+0.5)/(df+0.5))*f*2.5/(f+1.5*(0.25+0.75*sum(d.values())/avg))
        scores.append(score)
    return scores


class Hybrid:
    def __init__(self, model_path=None, demo=False):
        self.demo = demo
        self.model = None
        if not demo:
            from sentence_transformers import SentenceTransformer
            path = Path(model_path or os.environ.get('E5_PATH', 'models/multilingual-e5-small'))
            if not path.is_dir(): raise RuntimeError('Yerel E5 modeli bulunamadı: '+str(path))
            self.model = SentenceTransformer(str(path), device='cpu', local_files_only=True, trust_remote_code=False)

    def rank(self, query, texts):
        if not texts: return []
        lex = bm25(query, texts)
        if self.demo:
            sem = [cosine(grams(query), grams(t)) for t in texts]
        else:
            v = self.model.encode(['query: '+query]+['passage: '+t for t in texts], normalize_embeddings=True)
            sem = (v[1:] @ v[0]).tolist()
        scores = [0.0]*len(texts)
        for values in (lex, sem):
            for rank, i in enumerate(sorted(range(len(texts)), key=lambda i: (-values[i],i)), 1):
                if values[i] > 0: scores[i] += 1/(60+rank)
        return sorted(range(len(texts)), key=lambda i:(-scores[i],i))


def graph_expand(selected, edges):
    selected = list(dict.fromkeys(selected))
    if not selected: return []
    adjacency = {}
    for a, _, b, _ in edges:
        adjacency.setdefault(a, []).append(b)
        adjacency.setdefault(b, []).append(a)
    included = set(selected)
    for target in selected[1:]:
        queue = deque([(selected[0], [selected[0]])]); seen = {selected[0]}
        while queue:
            node, path = queue.popleft()
            if node == target:
                included.update(path); break
            for nxt in sorted(adjacency.get(node, [])):
                if nxt not in seen: seen.add(nxt); queue.append((nxt,path+[nxt]))
    return sorted(included)


def retrieve(question, data, retriever, mode='rag', top_k=2):
    names = list(data['tables'])
    texts = [n+' '+data['tables'][n]['description']+' '+' '.join(k+' '+v for k,v in data['tables'][n]['columns'].items()) for n in names]
    if mode == 'base':
        return {'schema': data['tables'], 'foreign_keys':data['edges'], 'linked_columns':[], 'rules':[], 'examples':[], 'seeds':names}
    linked = []
    column_texts = [(n,c,n+' '+c+' '+desc) for n in names for c,desc in data['tables'][n]['columns'].items()]
    for i in retriever.rank(question,[t[2] for t in column_texts])[:4]:
        linked.append(list(column_texts[i][:2]))
    seeds = [names[i] for i in retriever.rank(question,texts)[:top_k]]
    chosen = graph_expand(seeds,data['edges'])
    # Sales rules require orders as well as order_items, even if not in the top-k.
    if 'order_items' in chosen and 'orders' in names: chosen = graph_expand(chosen+['orders'],data['edges'])
    rules = data['rules']
    examples = data['examples']
    # Only show examples whose referenced tables are available in the context.
    examples = [e for e in examples if set(re.findall(r'\blab\.(\w+)', e['sql'])).issubset(chosen)]
    return {'schema':{n:data['tables'][n] for n in chosen}, 'seeds':seeds,
            'linked_columns':[x for x in linked if x[0] in chosen],
            'foreign_keys':[e for e in data['edges'] if e[0] in chosen and e[2] in chosen],
            'rules':[rules[i] for i in retriever.rank(question,[r['question']+' '+r['answer'] for r in rules])[:2]],
            'examples':[examples[i] for i in retriever.rank(question,[r['question'] for r in examples])[:2]]}
