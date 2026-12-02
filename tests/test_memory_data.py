from sqldene.reflection import splits

def test_split():
    s=splits()
    assert {k:len(v) for k,v in s.items()}=={'train':300,'dev':60,'test':100}
    assert len({x['rule_id'] for x in s['train']})==30
    assert sum(x['rule_id']=='UNKNOWN' for x in s['test'])==10
