import pytest
from flask import Flask

import routes
import rate_limit


def test_project_name_accepts_safe_identifier():
    assert routes._validate_project_name("cliente-projeto_01.v2") == "cliente-projeto_01.v2"


@pytest.mark.parametrize("name", ["../secrets", "..", "a/../../b", "com espaço", "", "x" * 81])
def test_project_name_rejects_unsafe_identifier(name):
    with pytest.raises(ValueError):
        routes._validate_project_name(name)


def test_api_key_guard_fails_closed_when_server_key_missing(monkeypatch):
    monkeypatch.setattr(routes, "X_API_KEY", "")

    @routes.require_api_key
    def protected():
        return {"ok": True}

    app = Flask(__name__)
    app.add_url_rule("/protected", view_func=protected)
    response = app.test_client().get("/protected")
    assert response.status_code == 503
    assert response.get_json()["error"]


def test_api_key_guard_rejects_invalid_key(monkeypatch):
    monkeypatch.setattr(routes, "X_API_KEY", "expected-secret")

    @routes.require_api_key
    def protected():
        return {"ok": True}

    app = Flask(__name__)
    app.add_url_rule("/protected", view_func=protected)
    response = app.test_client().get("/protected", headers={"X-Api-Key": "wrong"})
    assert response.status_code == 401


def test_api_key_guard_accepts_valid_key(monkeypatch):
    monkeypatch.setattr(routes, "X_API_KEY", "expected-secret")

    @routes.require_api_key
    def protected():
        return {"ok": True}

    app = Flask(__name__)
    app.add_url_rule("/protected", view_func=protected)
    response = app.test_client().get("/protected", headers={"X-Api-Key": "expected-secret"})
    assert response.status_code == 200


def test_pdf_html_sanitizer_removes_scripts_and_event_handlers():
    dirty = '<h1>SDD</h1><script>alert(1)</script><img src=x onerror=alert(2)>'
    clean = routes._sanitize_sdd_html(dirty)
    assert "<h1>SDD</h1>" in clean
    assert "<script" not in clean
    assert "onerror" not in clean
    assert "<img" not in clean


def test_memory_rate_limit_blocks_after_threshold(monkeypatch):
    rate_limit._limits.clear()
    monkeypatch.setattr(rate_limit, "RATE_LIMIT_REQUESTS", 2)
    monkeypatch.setattr(rate_limit, "RATE_LIMIT_PERIOD", 60)
    assert rate_limit._is_rate_limited_memory("client-test") is False
    assert rate_limit._is_rate_limited_memory("client-test") is False
    assert rate_limit._is_rate_limited_memory("client-test") is True
