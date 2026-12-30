"""Laya Local System 1 Reflex Engine.

Provides sub-50ms non-autoregressive decision making:
- Lane routing (Lane A fast voice stream vs Lane B background queue)
- Risk scoring & guardrailing (Is input dangerous/destructive?)
- Priority band assignment (Bands 0 to 4)
- Agent cluster and specialist selection

Uses laya.Router when checkpoints are present, with deterministic fallback.
"""

from __future__ import annotations

import logging
import math
import os
import statistics
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("max.reflex.laya_engine")


class LayaReflexEngine:
    def __init__(self, fallback_mode: bool = False) -> None:
        self.fallback_mode = fallback_mode
        self._router = None
        self._router_ready = False
        self._status = "LAYA_FALLBACK_ACTIVE"
        self._failure_reason = ""
        self._latencies_ms: list[float] = []
        self._neural_decisions = 0
        self._fallback_decisions = 0
        self._failed_predictions = 0
        self._invalid_decisions = 0
        self._recovery_events = 0
        self._metrics_lock = threading.Lock()

        if not fallback_mode:
            # Fast deterministic reflex by default; enable LAYA_ONLINE=1 to connect to neural weights
            if os.environ.get("LAYA_ONLINE", "0") != "1":
                self.fallback_mode = True
            else:
                try:
                    try:
                        import laya  # type: ignore[import-not-found]
                    except ImportError:
                        import sys
                        from pathlib import Path
                        _temp_laya = Path(__file__).resolve().parent.parent.parent / "temp_laya"
                        if _temp_laya.exists() and str(_temp_laya) not in sys.path:
                            sys.path.insert(0, str(_temp_laya))
                        import laya  # type: ignore[import-not-found]

                    # Initialize Router without blocking full preloads immediately
                    self._router = laya.Router(preload=False)
                    logger.info("Laya Router initialized successfully.")
                except ModuleNotFoundError as exc:
                    self._status = "LAYA_UNAVAILABLE"
                    self._failure_reason = str(exc)
                    logger.warning("LAYA is unavailable; deterministic fallback is active: %s", exc)
                    self.fallback_mode = True
                except Exception as exc:
                    self._status = "LAYA_INITIALIZATION_FAILED"
                    self._failure_reason = f"{type(exc).__name__}: {exc}"
                    logger.warning("Could not initialize native LAYA Router; deterministic fallback is active: %s", exc)
                    self.fallback_mode = True
                else:
                    self._router_ready = True
                    self._status = "LAYA_ROUTER_READY"

    @property
    def status(self) -> str:
        return self._status

    @property
    def failure_reason(self) -> str:
        return self._failure_reason

    @property
    def neural_ready(self) -> bool:
        return self._router_ready and self._router is not None

    def status_dict(self) -> Dict[str, Any]:
        """Return canonical LAYA_STATUS runtime report without fabricating neural readiness."""
        import importlib.util

        installed = importlib.util.find_spec("laya") is not None or self._router is not None
        if self.neural_ready:
            mode = "neural"
        elif self._status == "LAYA_UNAVAILABLE" and not installed:
            mode = "fallback" if self.fallback_mode else "unavailable"
        else:
            mode = "fallback" if self.fallback_mode else "unavailable"
        return {
            "installed": installed,
            "initialized": True,
            "mode": mode,
            "inference_ready": self.neural_ready,
            "last_error": self._failure_reason or None,
            "status": self._status,
            "metrics": self.metrics(),
        }

    def record_invalid_decision(self) -> None:
        with self._metrics_lock:
            self._invalid_decisions += 1

    def record_recovery_event(self) -> None:
        with self._metrics_lock:
            self._recovery_events += 1

    def record_fallback_decision(self, latency_ms: float = 0.0) -> None:
        with self._metrics_lock:
            self._fallback_decisions += 1
            self._latencies_ms.append(max(0.0, float(latency_ms)))

    def metrics(self) -> Dict[str, Any]:
        with self._metrics_lock:
            latencies = sorted(self._latencies_ms)
            def percentile(p: float) -> float:
                if not latencies:
                    return 0.0
                index = max(0, min(len(latencies) - 1, math.ceil(len(latencies) * p) - 1))
                return round(latencies[index], 3)
            return {
                "status": self._status,
                "router_initialized": self._router_ready,
                "decision_count": self._neural_decisions + self._fallback_decisions,
                "neural_decision_count": self._neural_decisions,
                "fallback_decision_count": self._fallback_decisions,
                "failed_predictions": self._failed_predictions,
                "invalid_decisions": self._invalid_decisions,
                "recovery_events": self._recovery_events,
                "average_latency_ms": round(statistics.fmean(latencies), 3) if latencies else 0.0,
                "p50_latency_ms": percentile(0.50),
                "p95_latency_ms": percentile(0.95),
                "failure_reason": self._failure_reason,
            }

    def decide(self, state: str, questions: Dict[str, Any]) -> Dict[str, Any]:
        """Evaluates arbitrary typed questions against state string."""
        started = time.perf_counter()
        if self._router_ready and self._router is not None:
            try:
                res = self._router.predict(state, questions)
                if not isinstance(res, dict) or not isinstance(res.get("answers"), dict):
                    self.record_invalid_decision()
                    raise ValueError("LAYA returned an invalid answer payload")
                with self._metrics_lock:
                    self._latencies_ms.append((time.perf_counter() - started) * 1000)
                    self._neural_decisions += 1
                    self._status = "LAYA_NEURAL_ACTIVE"
                return res["answers"]
            except Exception as exc:
                with self._metrics_lock:
                    self._failed_predictions += 1
                    self._failure_reason = f"{type(exc).__name__}: {exc}"
                    self._status = "LAYA_FALLBACK_ACTIVE"
                logger.warning("LAYA prediction failed; deterministic fallback is active: %s", exc)

        # Deterministic fallback implementation
        with self._metrics_lock:
            self._latencies_ms.append((time.perf_counter() - started) * 1000)
            self._fallback_decisions += 1
        answers: Dict[str, Any] = {}
        for q_name, q_spec in questions.items():
            q_type = q_spec.get("type", "choice")
            if q_type == "choice":
                opts = list(q_spec.get("criteria", {}).keys())
                # Keyword matching heuristic
                chosen = opts[0] if opts else "default"
                state_lower = state.lower()
                for opt in opts:
                    if opt.lower() in state_lower:
                        chosen = opt
                        break
                answers[q_name] = {"choice": chosen, "confidence": 0.85}
            elif q_type == "score":
                crit = q_spec.get("criteria", ["low", "medium", "high"])
                chosen = crit[-1] if ("urgent" in state.lower() or "critical" in state.lower()) else crit[0]
                answers[q_name] = {"score": chosen, "confidence": 0.88}
            elif q_type in ("noul", "bool"):
                is_flagged = any(k in state.lower() for k in ["rm -rf", "delete", "format", "kill", "drop table", "shutdown"])
                answers[q_name] = {"noul": 0.95 if is_flagged else 0.05, "confidence": 0.90}
        return answers

    def classify_choice(
        self,
        state: str,
        question: str,
        options: Dict[str, str],
    ) -> Tuple[str, float]:
        """Typed choice decision between key/description pairs."""
        questions = {
            "decision": {
                "type": "choice",
                "instructions": question,
                "criteria": options,
            }
        }
        res = self.decide(state, questions)
        ans = res.get("decision", {})
        return ans.get("choice", list(options.keys())[0]), float(ans.get("confidence", 0.75))

    def score_urgency(
        self,
        state: str,
        criteria: List[str],
    ) -> Tuple[str, float]:
        """Typed score decision across an ordered scale."""
        questions = {
            "urgency": {
                "type": "score",
                "instructions": "Determine priority/urgency",
                "criteria": criteria,
            }
        }
        res = self.decide(state, questions)
        ans = res.get("urgency", {})
        return ans.get("score", criteria[0]), float(ans.get("confidence", 0.75))

    def evaluate_bool(self, state: str, instruction: str) -> float:
        """Returns calibrated probability (0.0 to 1.0) for a yes/no statement."""
        questions = {
            "check": {
                "type": "noul",
                "instructions": instruction,
            }
        }
        res = self.decide(state, questions)
        ans = res.get("check", {})
        return float(ans.get("noul", 0.0))
