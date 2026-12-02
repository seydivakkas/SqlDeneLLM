import pytest
from benchmark.cases import cases
from benchmark.robustness import variants
from sqldene.rag import catalog
from sqldene.runtime import validate

@pytest.mark.parametrize('case',cases(),ids=lambda c:c['id'])
def test_reference_validation(case):
    pytest.importorskip('sqlglot')
    assert validate(case['sql'],catalog()['tables'])

def test_variants():
    originals={c['id']:c for c in cases()}
    assert len(variants(cases()))==12
    for c in variants(cases()):
        source=originals[c['source_id']]
        assert c['sql']==source['sql'] and c['question']!=source['question']
