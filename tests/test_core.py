from sqldene.rag import tokens, bm25, graph_expand, retrieve, Hybrid, catalog
from sqldene.evaluate import normalize
from decimal import Decimal


def test_tr(): assert tokens('İŞ IŞIK Çığ')==['is','isik','cig']
def test_bm25(): assert bm25('ciro',['net ciro','müşteri'])[0]>0
def test_graph(): assert graph_expand(['customers','products'],catalog()['edges'])==['customers','order_items','orders','products']
def test_demo():
    data=catalog(); out=retrieve('müşteri ciro',data,Hybrid(demo=True)); assert out['schema'] and out['rules'] and out['examples']; assert 'order_items' in out['schema']; assert 'orders' in out['schema']
def test_base(): assert len(retrieve('x',catalog(),None,'base')['schema'])==4
def test_result_compare(): assert normalize([(Decimal('2.00'),),(1,)])==normalize([(1,),(2,)])
def test_eval_separate():
    import json
    from sqldene.rag import ROOT
    assert not {e['question'] for e in catalog()['examples']} & {e['question'] for e in json.loads((ROOT/'data/eval.json').read_text())}
