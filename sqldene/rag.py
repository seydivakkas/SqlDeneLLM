import json
import math
import os
import re
from collections import Counter, deque, OrderedDict
from .knowledge import enrich_catalog, query_links, expand_query
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def catalog():
    return enrich_catalog(json.loads((ROOT / 'data/catalog.json').read_text(encoding='utf-8')))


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
        self._passages = OrderedDict()
        self._queries = OrderedDict()
        self.cache_hits = 0
        self.cache_misses = 0
        if not demo:
            from sentence_transformers import SentenceTransformer
            path = Path(model_path or os.environ.get('E5_PATH', 'models/multilingual-e5-small'))
            if not path.is_dir(): raise RuntimeError('Yerel E5 modeli bulunamadı: '+str(path))
            self.model = SentenceTransformer(str(path), device='cpu', local_files_only=True, trust_remote_code=False)

    def _cached(self, cache, key, compute, limit=64):
        if key in cache:
            self.cache_hits += 1
            cache.move_to_end(key)
            return cache[key]
        self.cache_misses += 1
        value = compute()
        cache[key] = value
        if len(cache)>limit: cache.popitem(last=False)
        return value

    def scores(self, query, texts):
        if not texts: return []
        expanded=expand_query(query)
        lex = bm25(expanded, texts)
        if self.demo:
            sem = [cosine(grams(query), grams(t)) for t in texts]
        else:
            passages=tuple(texts)
            pv=self._cached(self._passages,passages,lambda:self.model.encode(['passage: '+t for t in passages],normalize_embeddings=True))
            qv=self._cached(self._queries,query,lambda:self.model.encode(['query: '+query],normalize_embeddings=True)[0],limit=256)
            sem=(pv @ qv).tolist()
        scores=[0.0]*len(texts)
        ranks=[]
        for values in (lex,sem):
            order=sorted(range(len(texts)),key=lambda i:(-values[i],i))
            rankmap={i:rank for rank,i in enumerate(order,1)}
            ranks.append(rankmap)
            for i in order:
                if values[i]>0: scores[i]+=1/(60+rankmap[i])
        return [{'index':i,'bm25':lex[i],'semantic':sem[i],'rrf':scores[i],'bm25_rank':ranks[0][i],'semantic_rank':ranks[1][i]} for i in sorted(range(len(texts)),key=lambda i:(-scores[i],i))]

    def rank(self, query, texts):
        return [x['index'] for x in self.scores(query,texts)]

    def cache_info(self):
        return {'hits':self.cache_hits,'misses':self.cache_misses,'passage_batches':len(self._passages),'queries':len(self._queries)}

    def clear_cache(self):
        self._passages.clear(); self._queries.clear(); self.cache_hits=0; self.cache_misses=0


def graph_expand(selected, edges):
    from .fk_graph import connection_plan
    return connection_plan(selected,edges)['tables']


def retrieve(question, data, retriever, mode='rag', top_k=2):
    from .context import build_context
    from .fk_graph import connection_plan
    names=list(data['tables'])
    if mode=='base':
        return {'schema':data['tables'],'foreign_keys':data['edges'],'linked_columns':[],'rules':[],'examples':[],'seeds':names}
    if retriever is None: raise ValueError('RAG retriever gerekli.')
    texts=[n+' '+data['tables'][n]['description']+' '+' '.join(k+' '+v for k,v in data['tables'][n]['columns'].items()) for n in names]
    column_texts=[(n,c,n+' '+c+' '+desc) for n in names for c,desc in data['tables'][n]['columns'].items()]
    links=query_links(question)
    linked=[]
    exact_tables=[]
    for link in links:
        target=link['target'].split('=')[0]
        parts=target.split('.')
        if parts[0] in names:
            exact_tables.append(parts[0])
            if len(parts)==2 and parts[1] in data['tables'][parts[0]]['columns']:
                linked.append(parts)
        elif target=='BR03': exact_tables.append('orders')
        elif target=='BR17': exact_tables.extend(['customers','orders'])
    for i in retriever.rank(question,[t[2] for t in column_texts])[:4]:
        linked.append(list(column_texts[i][:2]))
    linked=list(dict.fromkeys(tuple(x) for x in linked))
    seeds=list(dict.fromkeys(exact_tables+[names[i] for i in retriever.rank(question,texts)[:top_k]]))
    if 'order_items' in seeds and 'orders' in names: seeds.append('orders')
    plan=connection_plan(seeds,data['edges'])
    chosen=plan['tables']
    rules=data['rules']; examples=data['examples']
    examples=[e for e in examples if set(re.findall(r'\blab\.(\w+)',e['sql'])).issubset(chosen)]
    return build_context(data,chosen,seeds,linked,plan,
        [rules[i] for i in retriever.rank(question,[r['question']+' '+r['answer'] for r in rules])[:3]],
        [examples[i] for i in retriever.rank(question,[r['question'] for r in examples])[:3]])
