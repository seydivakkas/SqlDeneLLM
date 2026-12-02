def category(stage, error):
    if stage=='oracle': return 'oracle_error'
    if stage=='retrieval': return 'retrieval_error'
    if stage=='generation': return 'model_error'
    code=getattr(error,'sqlstate',None)
    if code=='42703': return 'unknown_column'
    if code=='42P01': return 'unknown_table'
    if code=='42601': return 'sql_syntax'
    if code=='57014': return 'timeout'
    if code=='42501': return 'permission_denied'
    if type(error).__name__=='ParseError': return 'sql_syntax'
    if isinstance(error,ValueError): return 'validator_rejection'
    return 'execution_error'
