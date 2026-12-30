"""
Central Verification Engine (Task 8.1)
=====================================

Multi-tier verification system aggregating deterministic before/after
verification checks across processes, files, windows, and active probes.

Verification Levels (Master Spec Section 14):
  - L0_EXECUTION:   Action completed without unhandled exceptions.
  - L1_OBSERVATION: Target entity exists (process running, file on disk, window created).
  - L2_SEMANTIC:    Target state matches contract (file contents, window title, UIA property).
  - L3_PROBE:       Functional verification (independent test pass, network probe, health check).

Rule 1-H1: UNKNOWN is NEVER treated as SUCCESS.
"""

from __future__ import annotations

import enum
import logging
import time
from pathlib import Path
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Union

from core.contracts import ActionRequest, VerificationOutcome

logger = logging.getLogger("max.verification.engine")


class VerificationLevel(enum.IntEnum):
    """Hierarchical verification assurance levels."""
    L0_EXECUTION = 0
    L1_OBSERVATION = 1
    L2_SEMANTIC = 2
    L3_PROBE = 3


@dataclass
class VerificationReport:
    """Detailed audit report of a verification evaluation."""
    outcome: VerificationOutcome
    level: VerificationLevel = VerificationLevel.L0_EXECUTION
    details: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)

    @property
    def is_verified(self) -> bool:
        return self.outcome == VerificationOutcome.SUCCESS


def poll_until(
    check_fn: Callable[[], VerificationReport],
    timeout: float = 3.0,
    interval: float = 0.2,
) -> VerificationReport:
    """
    Polls check_fn until it returns a SUCCESS report or timeout expires.
    Eliminates race conditions with slow-spawning UI and processes.
    """
    deadline = time.monotonic() + timeout
    last_report: Optional[VerificationReport] = None

    while time.monotonic() < deadline:
        try:
            report = check_fn()
            last_report = report
            if report.outcome == VerificationOutcome.SUCCESS:
                return report
        except Exception as exc:
            last_report = VerificationReport(
                outcome=VerificationOutcome.UNKNOWN,
                details={"error": str(exc)},
                errors=[str(exc)],
            )
        time.sleep(interval)

    # If timeout expired without SUCCESS:
    if last_report and last_report.outcome == VerificationOutcome.FAILURE:
        return last_report

    return VerificationReport(
        outcome=VerificationOutcome.FAILURE,
        level=last_report.level if last_report else VerificationLevel.L1_OBSERVATION,
        details={
            "timeout_seconds": timeout,
            "last_details": last_report.details if last_report else {},
        },
        errors=[f"Verification timed out after {timeout:.1f}s without reaching SUCCESS"],
    )


class VerificationEngine:
    """
    Engine coordinating multi-level verification of executed actions.
    """

    def __init__(
        self,
        file_verifier: Any = None,
        process_verifier: Any = None,
        window_verifier: Any = None,
        element_verifier: Any = None,
    ) -> None:
        self._file_verifier = file_verifier
        self._process_verifier = process_verifier
        self._window_verifier = window_verifier
        self._element_verifier = element_verifier

    @property
    def file_verifier(self):
        if self._file_verifier is None:
            from core.verification.file_verifier import FileVerifier
            self._file_verifier = FileVerifier()
        return self._file_verifier

    @property
    def process_verifier(self):
        if self._process_verifier is None:
            from core.verification.process_verifier import ProcessVerifier
            self._process_verifier = ProcessVerifier()
        return self._process_verifier

    @property
    def window_verifier(self):
        if self._window_verifier is None:
            from core.verification.window_verifier import WindowVerifier
            self._window_verifier = WindowVerifier()
        return self._window_verifier

    @property
    def element_verifier(self):
        if self._element_verifier is None:
            from core.verification.element_verifier import ElementVerifier
            self._element_verifier = ElementVerifier()
        return self._element_verifier

    def evaluate(self, reports: List[VerificationReport]) -> VerificationReport:
        """Aggregates multiple verification reports into a unified verdict."""
        if not reports:
            return VerificationReport(
                outcome=VerificationOutcome.UNKNOWN,
                details={"reason": "No verification checks provided"},
            )

        all_details: Dict[str, Any] = {}
        all_errors: List[str] = []
        max_level = max(r.level for r in reports)

        for idx, rep in enumerate(reports):
            all_details[f"check_{idx}"] = rep.details
            all_errors.extend(rep.errors)

        if any(rep.outcome == VerificationOutcome.FAILURE for rep in reports):
            return VerificationReport(
                outcome=VerificationOutcome.FAILURE,
                level=max_level,
                details=all_details,
                errors=all_errors,
            )

        if any(rep.outcome == VerificationOutcome.UNKNOWN for rep in reports):
            return VerificationReport(
                outcome=VerificationOutcome.UNKNOWN,
                level=max_level,
                details=all_details,
                errors=all_errors,
            )

        return VerificationReport(
            outcome=VerificationOutcome.SUCCESS,
            level=max_level,
            details=all_details,
            errors=[],
        )

    def verify_action(self, request: ActionRequest, output: Any) -> VerificationReport:
        """
        Evaluates an action execution and produces an evidence-backed verification report.
        """
        params = request.parameters or {}
        action = request.action.lower()

        # 1. Explicit structured evidence from an action handler.
        if isinstance(output, dict):
            if output.get("verified") is True:
                return VerificationReport(
                    outcome=VerificationOutcome.SUCCESS,
                    level=VerificationLevel.L2_SEMANTIC,
                    details=output,
                )
            if output.get("verified") is False:
                return VerificationReport(
                    outcome=VerificationOutcome.FAILURE,
                    level=VerificationLevel.L2_SEMANTIC,
                    details=output,
                    errors=[output.get("error", "Action marked unverified by handler")],
                )
            if output.get("error"):
                return VerificationReport(
                    outcome=VerificationOutcome.FAILURE,
                    level=VerificationLevel.L0_EXECUTION,
                    details={"output": output},
                    errors=[str(output.get("error"))],
                )

        # 2. Verify file-controller mutations against the actual requested
        # target. Arbitrary verify_file/process/window fields supplied by a
        # model are deliberately ignored: they can point at unrelated state.
        if action == "file_controller":
            report = self._verify_file_controller(params)
            if report is not None:
                return report

        if action == "browser_control" and isinstance(output, dict):
            if str(params.get("action", "")).lower() in {"go_to", "new_tab"}:
                current_url = output.get("current_url")
                expected_url = params.get("url")
                if (output.get("evidence_source") == "playwright_page_url"
                        and isinstance(current_url, str) and isinstance(expected_url, str)):
                    from core.verification.url_verifier import URLVerifier
                    expected_host = _url_host(expected_url)
                    if expected_host:
                        return URLVerifier().verify_url_domain(current_url, expected_host)

        # 3. Verify command-style launch against the process name the action
        # itself requested, never a separate model-provided verify_process.
        if action == "launch_app":
            app_name = params.get("app_name") or params.get("name")
            if app_name:
                return poll_until(
                    lambda: self.process_verifier.verify_process_running(str(app_name)),
                    timeout=float(params.get("verify_timeout", 2.0)),
                )

        # 4. Explicit verification for legacy actions remains action-bound.
        if params.get("verify") is True:
            if action in ("file_write", "create_file", "write_file"):
                path = params.get("path") or params.get("file_path")
                if path:
                    content = params.get("content")
                    if content and isinstance(content, str):
                        snippet = content[:64] if len(content) > 64 else content
                        return self.file_verifier.verify_file_content(path, snippet)
                    return self.file_verifier.verify_files_exist([path])

        if action in ("run_command", "exec_command", "run_test", "terminal"):
            # Check exit code in output if present
            if isinstance(output, dict) and "exit_code" in output:
                return self.process_verifier.verify_exit_code(output["exit_code"], expected_code=0)

        if action == "reminder" and isinstance(output, dict):
            rem_id = output.get("reminder_id") or output.get("id")
            if isinstance(rem_id, str) and rem_id.strip():
                try:
                    from pathlib import Path
                    from workers.reminder_worker import ReminderWorker
                    db_path = output.get("db_path") or (Path.home() / ".MAX" / "reminders.db")
                    with ReminderWorker(db_path) as worker:
                        matches = [r for r in worker.list_reminders() if r.id == rem_id]
                        if matches:
                            return VerificationReport(
                                outcome=VerificationOutcome.SUCCESS,
                                level=VerificationLevel.L2_SEMANTIC,
                                details={"reminder_id": rem_id, "status": matches[0].status},
                            )
                        return VerificationReport(
                            outcome=VerificationOutcome.FAILURE,
                            level=VerificationLevel.L2_SEMANTIC,
                            details={"reminder_id": rem_id},
                            errors=[f"Reminder '{rem_id}' was not found in database."],
                        )
                except Exception as exc:
                    return VerificationReport(
                        outcome=VerificationOutcome.UNKNOWN,
                        level=VerificationLevel.L1_OBSERVATION,
                        details={"reminder_id": rem_id, "error": str(exc)},
                        errors=[str(exc)],
                    )

        # An exception-free handler call proves only that Python returned. It
        # does not prove the requested state change happened. Keep the result
        # UNKNOWN until an explicit verifier or handler evidence establishes a
        # postcondition.
        return VerificationReport(
            outcome=VerificationOutcome.UNKNOWN,
            level=VerificationLevel.L0_EXECUTION,
            details={"action": request.action, "status": "handler_returned_without_postcondition_evidence"},
        )

    def _verify_file_controller(self, params: dict[str, Any]) -> VerificationReport | None:
        """Check supported file mutations when their exact target is known."""
        operation = str(params.get("action", "")).strip().lower()
        raw_path = params.get("path")
        if not isinstance(raw_path, str) or not raw_path.strip():
            return None
        base = Path(raw_path).expanduser()
        if not base.is_absolute():
            # The file controller supports user-facing aliases such as
            # "desktop" and "documents". Resolve those using its own path
            # helper so verification checks the same target as execution.
            try:
                from actions.file_controller import _resolve_path
                base = _resolve_path(raw_path)
            except Exception:
                return None
        name = params.get("name")
        target = base / name if isinstance(name, str) and name else base

        if operation == "create_folder":
            return self.file_verifier.verify_path_exists(str(target))
        if operation in {"create_file", "write"}:
            content = params.get("content")
            if not isinstance(content, str):
                return self.file_verifier.verify_path_exists(str(target))
            return self.file_verifier.verify_file_content(str(target), content)
        if operation == "delete":
            return self.file_verifier.verify_file_absent(str(target))
        if operation == "copy" or operation == "move":
            raw_destination = params.get("destination")
            if not isinstance(raw_destination, str) or not raw_destination.strip():
                return None
            destination = Path(raw_destination).expanduser()
            if not destination.is_absolute():
                try:
                    from actions.file_controller import _resolve_path
                    destination = _resolve_path(raw_destination)
                except Exception:
                    return None
            target_destination = destination / target.name if destination.is_dir() else destination
            dest_report = self.file_verifier.verify_path_exists(str(target_destination))
            if operation == "copy" or dest_report.outcome != VerificationOutcome.SUCCESS:
                return dest_report
            return self.evaluate([
                dest_report,
                self.file_verifier.verify_file_absent(str(target)),
            ])
        if operation == "rename":
            new_name = params.get("new_name")
            if not isinstance(new_name, str) or not new_name:
                return None
            return self.evaluate([
                self.file_verifier.verify_path_exists(str(target.parent / new_name)),
                self.file_verifier.verify_file_absent(str(target)),
            ])
        return None


def _url_host(value: str) -> str | None:
    from urllib.parse import urlparse

    candidate = value.strip()
    if not candidate:
        return None
    parsed = urlparse(candidate if "://" in candidate else f"https://{candidate}")
    return parsed.hostname.lower() if parsed.hostname else None
