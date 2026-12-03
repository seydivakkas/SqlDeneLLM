"""16 sayfalı TRSQL Studio Streamlit arayüzü kabul testleri."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from arayuz import sayfalar as pages

APP_PATH = Path(__file__).resolve().parent.parent / "uygulama.py"


def test_pages_registry_has_16_pages() -> None:
    assert len(pages.PAGES) == 16


def test_streamlit_app_renders_without_exception() -> None:
    at = AppTest.from_file(str(APP_PATH), default_timeout=15)
    at.run()
    assert not at.exception
    assert len(at.title) >= 1
