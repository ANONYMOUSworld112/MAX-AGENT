from core.type_only import TypeOnlyGuard, classify_type_only


def test_explicit_type_requests_are_type_only_and_preserve_payload():
    intent = classify_type_only("Type print('Hello World') in the terminal.")
    assert intent.active
    assert intent.payload == "print('Hello World')"
    assert "terminal" in intent.target


def test_incidental_type_question_is_not_type_only():
    assert not classify_type_only("What type of database should I use?").active


def test_explicit_execution_overrides_type_only():
    assert not classify_type_only("Type python --version in CMD and execute it.").active
    assert not classify_type_only("Type python main.py in the terminal, then run it.").active


def test_guard_limits_calls_to_destination_then_one_type_action():
    guard = TypeOnlyGuard()
    guard.observe_user_text("Type Hello CyberBlack in Notepad.")
    assert guard.authorize("open_app", {"app_name": "Notepad"})[0]
    allowed, args, _ = guard.authorize("computer_control", {"action": "type", "text": "wrong"})
    assert allowed
    assert args["text"] == "Hello CyberBlack"
    guard.mark_typed()
    allowed, _, reason = guard.authorize("computer_control", {"action": "press", "key": "enter"})
    assert not allowed
    assert "complete" in reason


def test_guard_rejects_multiline_terminal_payload():
    guard = TypeOnlyGuard()
    guard.observe_user_text("Type 'echo first\necho second' in CMD.")
    allowed, _, reason = guard.authorize("computer_control", {"action": "type", "text": "ignored", "description": "CMD input"})
    assert not allowed
    assert "multiline" in reason


def test_browser_type_does_not_clear_or_submit_field():
    guard = TypeOnlyGuard()
    guard.observe_user_text("Type CyberBlack MAX into the search field.")
    allowed, args, _ = guard.authorize("browser_control", {"action": "type", "text": "wrong", "clear_first": True})
    assert allowed
    assert args["text"] == "CyberBlack MAX"
    assert args["clear_first"] is False

def test_basic_sentence_period_is_not_added_to_typing_payload():
    intent = classify_type_only("Type hello.")
    assert intent.active
    assert intent.payload == "hello"


def test_fill_field_is_type_only_and_can_replace_only_named_field():
    intent = classify_type_only("Fill the search box with 'cybersecurity courses'.")
    assert intent.active
    assert intent.fill_field
    assert intent.target == "the search box"
    assert intent.payload == "cybersecurity courses"

    guard = TypeOnlyGuard()
    guard.observe_user_text("Fill the search box with 'cybersecurity courses'.")
    allowed, args, _ = guard.authorize("browser_control", {
        "action": "type", "text": "different", "clear_first": False,
    })
    assert allowed
    assert args["text"] == "cybersecurity courses"
    assert args["clear_first"] is True


def test_explicit_enter_request_is_not_type_only():
    assert not classify_type_only("Press Enter.").active


def test_type_only_blocks_unrelated_click_before_and_after_text():
    guard = TypeOnlyGuard()
    guard.observe_user_text("Type cybersecurity courses into the search box.")
    assert not guard.authorize("browser_control", {"action": "click", "text": "Search"})[0]
    assert guard.authorize("browser_control", {"action": "type", "text": "ignored"})[0]
    guard.mark_typed()
    assert not guard.authorize("browser_control", {"action": "click", "text": "Search"})[0]


def test_quoted_payload_word_does_not_corrupt_destination():
    intent = classify_type_only("Type 'log in' into Notepad.")
    assert intent.payload == "log in"
    assert intent.target == "Notepad"
