from benchmark.diagnostics import category
def test_error_categories():
    assert category('oracle',ValueError())=='oracle_error'
    assert category('generation',TimeoutError())=='model_error'
    assert category('execution',ValueError())=='validator_rejection'
    class Fake(Exception): sqlstate='42703'
    assert category('execution',Fake())=='unknown_column'
