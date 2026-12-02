"""Versioned schema metadata and Turkish phrase mappings."""
import json
import re
from functools import lru_cache
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'

def load_json(name):
    return json.loads((DATA/name).read_text(encoding='utf-8'))

def schema_dictionary(): return load_json('schema_dictionary.json')
def synonyms(): return load_json('turkish_synonyms.json')
def few_shots():
    return [json.loads(line) for line in (DATA/'few_shot.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]

def normalized(s):
    return ' '.join(re.findall(r'\w+',s.translate(str.maketrans({'I':'ı','İ':'i'})).lower().translate(str.maketrans('çğıöşü','cgiosu'))))

@lru_cache(maxsize=1)
def phrase_index():
    return sorted([(normalized(x['term']),x) for x in synonyms()],key=lambda z:-len(z[0]))

def query_links(question):
    q=' '+normalized(question)+' '
    found=[]; occupied=[]
    for phrase,x in phrase_index():
        for m in re.finditer(r'(?<!\w)'+re.escape(phrase)+r'(?!\w)',q):
            if any(m.start()<end and m.end()>start for start,end in occupied): continue
            occupied.append((m.start(),m.end())); found.append(x)
    return found

def expand_query(question):
    # Append canonical identifiers only; never replace user text or numeric/date literals.
    keys=list(dict.fromkeys(x['target'].replace('.',' ').replace('=',' ') for x in query_links(question)))
    return question+' '+ ' '.join(keys) if keys else question

def enrich_catalog(data):
    meta=schema_dictionary()['tables']
    by_target={}
    for x in synonyms():
        by_target.setdefault(x['target'].split('=')[0],[]).append(x['term'])
    for table,t in data['tables'].items():
        t['description']+=' '+' '.join(by_target.get(table,[]))
        for col,desc in t['columns'].items():
            extra=meta.get(table,{}).get('columns',{}).get(col,{})
            phrases=by_target.get(table+'.'+col,[])
            t['columns'][col]=' '.join(dict.fromkeys([desc,extra.get('description_tr',''),*phrases]))
    data['examples']=few_shots()
    return data
