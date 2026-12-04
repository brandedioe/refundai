"""Gemini provider tests: routing, live-call parsing and failure fallback.

The Gemini path is tested with a stubbed `google.genai` module so no real
API key or network call is needed. The live call itself is verified by
running the app with a real key (the header then shows "AI: Gemini").
"""

import json
import sys
import types

from app.ai import analyse_refund
from app.config import settings


def _install_fake_genai(monkeypatch, payload=None, exc=None):
    """Stub `google` / `google.genai` in sys.modules.

    The fake client returns `payload` as the model reply, or raises `exc`
    to simulate an API failure."""
    fake_response = types.SimpleNamespace(
        text=json.dumps(payload) if payload is not None else "{}"
    )

    class FakeModels:
        def generate_content(self, **kwargs):
            if exc is not None:
                raise exc
            return fake_response

    class FakeClient:
        def __init__(self, api_key=None):
            self.api_key = api_key
            self.models = FakeModels()

    fake_genai = types.SimpleNamespace(
        Client=FakeClient,
        types=types.SimpleNamespace(
            GenerateContentConfig=lambda **kwargs: kwargs
        ),
    )
    fake_google = types.SimpleNamespace(genai=fake_genai)
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)


def _kwargs(**overrides):
    base = dict(
        reason="The headphones arrived damaged, one ear cup is cracked.",
        reason_category="damaged",
        amount_usd=89.0,
        order_price=89.0,
        product_name="Wireless headphones",
        is_final_sale=False,
        age_days=3,
        is_flagged=False,
        policy_decision="approved",
        policy_reasons=[],
        injection_flags=[],
    )
    base.update(overrides)
    return base


def test_gemini_routing_when_only_gemini_key_is_set(monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "")
    monkeypatch.setattr(settings, "gemini_api_key", "test-gemini-key")
    assert settings.ai_provider == "gemini"
    _install_fake_genai(monkeypatch, payload={
        "recommendation": "approved",
        "confidence": 0.9,
        "reasoning": "Genuine damaged item.",
        "customer_message": (
            "Thank you — your refund has been approved and will be "
            "returned to your original payment method within 3–5 business days."
        ),
        "suspicious": False,
        "flags": [],
    })
    result = analyse_refund(**_kwargs())
    assert result.mode == "gemini"
    assert result.recommendation == "approved"
    assert result.confidence == 0.9
    assert result.suspicious is False
    assert "approved" in result.customer_message.lower()


def test_gemini_failure_falls_back_and_is_labelled(monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "")
    monkeypatch.setattr(settings, "gemini_api_key", "test-gemini-key")
    _install_fake_genai(monkeypatch, exc=RuntimeError("API key not valid"))
    result = analyse_refund(**_kwargs())
    assert result.mode == "fallback"
    assert result.gemini_failed is True
    assert "API key not valid" in (result.gemini_error or "")


def test_openai_wins_when_both_keys_are_set(monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "test-openai-key")
    monkeypatch.setattr(settings, "gemini_api_key", "test-gemini-key")
    assert settings.ai_provider == "openai"
