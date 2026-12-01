from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.copilot_tools import load_monthly
from src.data_loader import load_workbook
from src.executive_workspace import WORKSPACE_TAB, notification_events, search_modules


def test_workspace_search_and_notifications_use_real_scope():
    assert search_modules("qualité données") == ("Data Quality Center",)
    assert search_modules("isolation forest") == ("Historical Anomalies",)
    assert not search_modules("unsupported keyword")
    events = notification_events(load_workbook(), load_monthly())
    assert len(events) == 1
    event = next(iter(events.values()))
    assert event["severity"] == "warning"
    assert event["target"] == "Data Quality Center" and "4 missing values" in event["text"][0]


def test_navigation_and_notification_session_state():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"))
    app.session_state[WORKSPACE_TAB] = "Executive Dashboard"
    app.run(timeout=30)
    assert not app.exception
    executive = next(tab for tab in app.tabs if tab.label == "Executive Dashboard")
    assert executive.get("plotly_chart")
    next(item for item in executive.radio if item.label.startswith("Workspace language")).set_value("Français").run(timeout=30)
    assert app.session_state["workspace-ui-language"] == "Français"
    executive = next(tab for tab in app.tabs if tab.label == "Executive Dashboard")
    executive.text_input[0].set_value("Notifications").run(timeout=30)
    executive = next(tab for tab in app.tabs if tab.label == "Executive Dashboard")
    next(button for button in executive.button if button.label == "Notifications").click().run(timeout=30)
    assert not app.exception and app.session_state[WORKSPACE_TAB] == "Notifications"
    inbox = next(tab for tab in app.tabs if tab.label == "Notifications")
    next(button for button in inbox.button if button.label == "Marquer lue").click().run(timeout=30)
    assert len(app.session_state["workspace-notification-read"]) == 1
