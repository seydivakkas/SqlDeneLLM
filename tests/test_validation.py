import pytest
pytest.importorskip('sqlglot')
from sqldene.runtime import validate
from sqldene.rag import catalog

@pytest.mark.parametrize('sql',['DELETE FROM lab.customers','SELECT * FROM pg_catalog.pg_class','SELECT * FROM customers; SELECT * FROM orders','SELECT pg_sleep(30) FROM customers','SELECT * INTO tmp FROM customers','SELECT * FROM customers FOR UPDATE','SELECT * FROM unknown'])
def test_rejected(sql):
    with pytest.raises(Exception): validate(sql,catalog()['tables'])

def test_select(): assert 'lab.customers' in validate('SELECT name FROM customers',catalog()['tables'])
