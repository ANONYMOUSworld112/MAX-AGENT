from core.reflex.laya_engine import LayaReflexEngine
from core.reflex.triage import PriorityBand, ReflexTriage


def test_laya_defaults_to_fallback_and_tracks_decisions(monkeypatch):
    monkeypatch.delenv("LAYA_ONLINE", raising=False)
    engine = LayaReflexEngine()
    assert engine.status == "LAYA_FALLBACK_ACTIVE"
    answer = engine.classify_choice("ordinary lookup", "choose", {"A": "a", "B": "b"})
    assert answer[0] == "A"
    metrics = engine.metrics()
    assert metrics["fallback_decision_count"] == 1
    assert metrics["neural_decision_count"] == 0


def test_laya_uses_neural_router_when_explicitly_enabled(monkeypatch):
    class FakeRouter:
        def __init__(self, preload=False):
            assert preload is False

        def predict(self, _state, _questions):
            return {"answers": {"decision": {"choice": "B", "confidence": 0.99}}}

    class FakeLaya:
        Router = FakeRouter

    monkeypatch.setitem(__import__("sys").modules, "laya", FakeLaya)
    monkeypatch.setenv("LAYA_ONLINE", "1")
    engine = LayaReflexEngine()
    assert engine.classify_choice("ordinary lookup", "choose", {"A": "a", "B": "b"})[0] == "B"
    metrics = engine.metrics()
    assert metrics["status"] == "LAYA_NEURAL_ACTIVE"
    assert metrics["neural_decision_count"] == 1
    assert metrics["fallback_decision_count"] == 0


def test_failed_laya_prediction_falls_back_and_records_failure(monkeypatch):
    class FakeRouter:
        def __init__(self, preload=False):
            pass

        def predict(self, _state, _questions):
            raise RuntimeError("test failure")

    class FakeLaya:
        Router = FakeRouter

    monkeypatch.setitem(__import__("sys").modules, "laya", FakeLaya)
    monkeypatch.setenv("LAYA_ONLINE", "1")
    engine = LayaReflexEngine()
    result = engine.classify_choice("ordinary lookup", "choose", {"A": "a", "B": "b"})
    assert result[0] == "A"
    metrics = engine.metrics()
    assert metrics["status"] == "LAYA_FALLBACK_ACTIVE"
    assert metrics["failed_predictions"] == 1
    assert metrics["fallback_decision_count"] == 1
    assert "test failure" in metrics["failure_reason"]


def test_emergency_triage_cannot_be_overridden_by_laya(monkeypatch):
    class FakeRouter:
        def __init__(self, preload=False):
            pass

        def predict(self, _state, questions):
            key = next(iter(questions))
            return {"answers": {key: {"choice": "BAND_4_MAINTENANCE", "confidence": 1.0}}}

    class FakeLaya:
        Router = FakeRouter

    monkeypatch.setitem(__import__("sys").modules, "laya", FakeLaya)
    monkeypatch.setenv("LAYA_ONLINE", "1")
    triage = ReflexTriage()
    assert triage.assign_priority("security breach") == PriorityBand.BAND_0_CRITICAL
    assert triage.engine.metrics()["neural_decision_count"] == 0

def test_failed_neural_priority_uses_rules_not_fallback_model_answer(monkeypatch):
    class FakeRouter:
        def __init__(self, preload=False):
            pass

        def predict(self, _state, _questions):
            raise RuntimeError("test failure")

    class FakeLaya:
        Router = FakeRouter

    monkeypatch.setitem(__import__("sys").modules, "laya", FakeLaya)
    monkeypatch.setenv("LAYA_ONLINE", "1")
    triage = ReflexTriage()
    assert triage.assign_priority("ordinary lookup") == PriorityBand.BAND_1_INTERACTIVE
    metrics = triage.engine.metrics()
    assert metrics["failed_predictions"] == 1
    assert metrics["fallback_decision_count"] == 1
