import json
import pytest
from ui.evidence import parse_report,summary

def test_summary():
    d={'mode':'rag','scope':'full','cases':2,'passed':1,'oracle_errors':0,'results':[{'status':'PASS'},{'status':'FAIL'}]}
    assert summary(parse_report(json.dumps(d)))['accuracy']==0.5
    d['passed']=2
    with pytest.raises(ValueError): parse_report(json.dumps(d))
