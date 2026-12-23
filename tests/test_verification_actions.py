import pytest

from core.contracts import ActionRequest, VerificationOutcome
from core.verification.engine import VerificationEngine


@pytest.mark.parametrize("field", ["verify_file", "verify_process", "verify_window"])
def test_unrelated_model_verification_target_cannot_prove_an_action(tmp_path, field):
    existing = tmp_path / "unrelated.txt"
    existing.write_text("already here", encoding="utf-8")
    request = ActionRequest(
        action="web_search",
        parameters={"query": "example", field: str(existing)},
    )

    report = VerificationEngine().verify_action(request, "completed")

    assert report.outcome is VerificationOutcome.UNKNOWN


def test_file_controller_write_requires_matching_disk_content(tmp_path):
    target = tmp_path / "result.txt"
    request = ActionRequest(
        action="file_controller",
        parameters={
            "action": "write", "path": str(tmp_path),
            "name": target.name, "content": "expected payload",
        },
    )

    report = VerificationEngine().verify_action(request, "Written to result.txt")

    assert report.outcome is VerificationOutcome.FAILURE
    assert report.details["file_path"] == str(target)


def test_file_controller_create_is_verified_from_disk(tmp_path):
    target = tmp_path / "result.txt"
    target.write_text("expected payload", encoding="utf-8")
    request = ActionRequest(
        action="file_controller",
        parameters={
            "action": "create_file", "path": str(tmp_path),
            "name": target.name, "content": "expected payload",
        },
    )

    report = VerificationEngine().verify_action(request, "File created: result.txt")

    assert report.outcome is VerificationOutcome.SUCCESS
    assert report.details["snippet_found"] is True


def test_browser_navigation_uses_playwright_page_url_as_evidence():
    request = ActionRequest(
        action="browser_control",
        parameters={"action": "go_to", "url": "https://example.com/jobs"},
    )
    output = {
        "current_url": "https://jobs.example.com/openings",
        "evidence_source": "playwright_page_url",
    }

    report = VerificationEngine().verify_action(request, output)

    assert report.outcome is VerificationOutcome.SUCCESS


def test_browser_navigation_rejects_domain_suffix_spoof():
    request = ActionRequest(
        action="browser_control",
        parameters={"action": "go_to", "url": "https://example.com"},
    )
    output = {
        "current_url": "https://example.com.attacker.invalid/",
        "evidence_source": "playwright_page_url",
    }

    report = VerificationEngine().verify_action(request, output)

    assert report.outcome is VerificationOutcome.FAILURE


def test_open_app_completion_requires_visible_window_evidence():
    request = ActionRequest(
        action="open_app", parameters={"app_name": "Calculator"},
    )

    unknown = VerificationEngine().verify_action(request, "Opened Calculator")
    verified = VerificationEngine().verify_action(request, {
        "verified": True,
        "evidence": {"app_name": "Calculator", "visible_app_window": True},
    })

    assert unknown.outcome is VerificationOutcome.UNKNOWN
    assert verified.outcome is VerificationOutcome.SUCCESS
