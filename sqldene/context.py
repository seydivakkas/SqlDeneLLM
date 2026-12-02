"""Compact SQL prompt context. Gold cases are never imported here."""
def build_context(data,chosen,seeds,linked,plan,rules,examples):
    schema={}
    for name in chosen:
        t=data['tables'][name]
        # Preserve every allowed column; bound verbose metadata rather than dropping schema.
        schema[name]={'description':t['description'][:240],
                      'columns':{c:d[:180] for c,d in t['columns'].items()}}
    return {'schema':schema,'foreign_keys':[e for e in data['edges'] if e[0] in chosen and e[2] in chosen],
            'join_plan':plan,'linked_columns':[list(x) for x in linked if x[0] in chosen],
            'rules':rules,'examples':[{k:e[k] for k in ('id','question','sql','verified') if k in e} for e in examples],
            'seeds':seeds}
