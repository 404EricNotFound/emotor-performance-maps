from __future__ import annotations

from pathlib import Path

import pytest


def test_streamlit_app_smoke():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    app_path = Path(__file__).resolve().parents[1] / "src" / "emotor" / "app.py"
    app = AppTest.from_file(str(app_path), default_timeout=90)
    app.run()
    assert not app.exception

    for widget in app.number_input:
        if widget.label == "Maximum speed [rpm]":
            widget.set_value(500.0)
        elif widget.label == "Torque step [Nm]":
            widget.set_value(100.0)
    app.button[0].click()
    app.run()
    assert not app.exception
    assert "result" in app.session_state
    assert len(app.session_state["result"].results) == 9
