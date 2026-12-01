"""Test helpers for selecting a page before a lazy Streamlit rerun."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.executive_workspace import WORKSPACE_TAB

APP = Path(__file__).resolve().parents[1] / "app.py"


def navigate(app, page):
    app.session_state[WORKSPACE_TAB] = page
    return app.run(timeout=30)


def open_view(page, language="English"):
    app = AppTest.from_file(str(APP))
    if language is not None:
        app.session_state["workspace-ui-language"] = language
    return navigate(app, page)
