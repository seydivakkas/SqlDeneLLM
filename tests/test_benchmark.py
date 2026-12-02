from benchmark.cases import cases, expected
from benchmark.data_factory import generate
from sqldene.rag import catalog

def test_registry():
    c=cases()
    assert len(c)==40 and len({x['id'] for x in c})==40
    assert not {x['question'] for x in c} & {x['question'] for x in catalog()['examples']}

def test_fixtures_and_oracles():
    for seed in (42,2026):
        rows=generate(seed)
        assert sum(map(len,rows.values()))==50250
        for name,data in rows.items():
            assert len({x[0] for x in data})==len(data)
        assert all(1<=x[1]<=1000 for x in rows['orders'])
        assert all(1<=x[1]<=14000 and 1<=x[2]<=250 for x in rows['order_items'])
        assert all(expected(c,rows) for c in cases())
