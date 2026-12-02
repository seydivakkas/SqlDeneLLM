import pytest
pytest.importorskip('streamlit')
from streamlit.testing.v1 import AppTest
from ui.pages import PAGES

def test_all_pages_render_without_models_or_database():
    app=AppTest.from_file('app.py',default_timeout=30).run()
    assert not app.exception
    assert len(PAGES)==12
    for title in PAGES:
        app.sidebar.radio(key='nav').set_value(title).run()
        assert not app.exception, title
        assert not app.error, title
        assert any(t.value==title for t in app.title), title

def test_demo_query_and_search():
    app=AppTest.from_file('app.py',default_timeout=30).run()
    app.sidebar.radio(key='nav').set_value('E5 Arama Laboratuvarı').run()
    app.button[0].click().run()
    assert not app.exception and not app.error
    assert len(app.dataframe)>0
    app.sidebar.radio(key='nav').set_value('Text-to-SQL').run()
    app.main.radio[0].set_value('demo').run()
    app.button[0].click().run()
    assert not app.exception and not app.error
    assert app.warning
