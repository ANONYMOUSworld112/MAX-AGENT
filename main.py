import platform as _platform
import subprocess as _subprocess

# ── Nuclear: force CREATE_NO_WINDOW on EVERY subprocess call on Windows ───────
# This patches Popen itself, so no per-file flag is needed anywhere.
if _platform.system() == "Windows":
    _OrigPopen = _subprocess.Popen

    class _Popen(_OrigPopen):
        def __init__(self, args, **kw):
            kw["creationflags"] = kw.get("creationflags", 0) | _subprocess.CREATE_NO_WINDOW
            kw.pop("startupinfo", None)   # drop any stale/shared STARTUPINFO
            super().__init__(args, **kw)

    _subprocess.Popen = _Popen

# ─────────────────────────────────────────────────────────────────────────────

# ── Console encoding ─────────────────────────────────────────────────────────
# Status lines in this app carry emoji and arrows ("📤 file_controller → Moved:
# a.txt → Documents/"). On a non-UTF-8 console — cp1254 on a Turkish Windows,
# cp1251 on a Russian one, cp932 on a Japanese one — printing one of those
# raises UnicodeEncodeError, and because the print sits after the tool's own
# try/except, the exception escapes into the receive loop and takes the session
# down. The assistant dies on a log line.
#
# Reconfiguring costs nothing and makes the app start the same way in every
# locale. `errors="replace"` is the belt and braces — a console that genuinely
# cannot render a glyph shows a box instead of killing the process.
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# ── Virtual Environment Auto-Switch & Pre-Flight Check ────────────────────────
import os as _os
import importlib.util
from pathlib import Path as _Path

_project_root = _Path(__file__).resolve().parent
_venv_python = _project_root / ".venv" / ("Scripts" if _os.name == "nt" else "bin") / ("python.exe" if _os.name == "nt" else "python")

# If invoked with an external/system Python that lacks dependencies, but .venv exists, re-exec with .venv:
if _venv_python.exists() and _Path(_sys.executable).resolve() != _venv_python.resolve():
    try:
        for _mod in ("sounddevice", "numpy", "google.genai"):
            if importlib.util.find_spec(_mod) is None:
                raise ImportError(_mod)
    except (ImportError, ModuleNotFoundError):
        if __name__ == "__main__" or (_sys.argv and _Path(_sys.argv[0]).resolve() == _Path(__file__).resolve()):
            import subprocess as _sp
            _cmd = [str(_venv_python), str(_Path(__file__).resolve())] + _sys.argv[1:]
            _sys.exit(_sp.call(_cmd))

# Validate required dependencies before attempting main imports:
_missing_pkgs = []
for _mod, _pkg in [
    ("sounddevice", "sounddevice"),
    ("numpy", "numpy"),
    ("google.genai", "google-genai"),
    ("PyQt6", "PyQt6"),
]:
    try:
        if importlib.util.find_spec(_mod) is None:
            _missing_pkgs.append(_pkg)
    except (ImportError, ModuleNotFoundError):
        _missing_pkgs.append(_pkg)

if _missing_pkgs:
    _py_exec = str(_venv_python) if _venv_python.exists() else _sys.executable
    print("\n" + "=" * 70)
    print("❌ CyberBlack AI-agent MAX: Missing required dependencies: " + ", ".join(_missing_pkgs))
    print(f"👉 Please install them using:\n   \"{_py_exec}\" -m pip install -r requirements.txt")
    print("=" * 70 + "\n")
    _sys.exit(1)

import asyncio
import re
import threading
import time
import json
import sys
import traceback
import uuid
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import numpy as np
    import sounddevice as sd
    from google import genai
    from google.genai import types
    from core.contracts import RiskLevel
    from core.freefall_runtime import FreefallGatewayAdapter
    from core.gateway import ExecutionGateway
    from core.live_gateway import LiveGatewayAdapter
else:
    np: Any = None
    sd: Any = None
    genai: Any = None
    types: Any = None
    RiskLevel: Any = None
    ExecutionGateway: Any = None
    FreefallGatewayAdapter: Any = None
    LiveGatewayAdapter: Any = None

from ui import MAXUI
from memory.memory_manager import (
    load_memory, update_memory, format_memory_for_prompt,
    save_session_summary, pop_last_session,
    search_memory, set_trim_notifier,
)

# The file-backed tools (open_app, web_search, browser_control, …) are no longer
# imported or declared here — they self-describe via a TOOL dict in their own
# actions/*.py file and are auto-discovered by core.action_loader at startup.
# Only tools that are tied to live-session state stay inline in this file
# (screen_process, close_camera, manage_monitor, shutdown_max, system_status,
# recall_memory, and undo). Personal memory writes use the execution gateway.
from actions.system_monitor    import SystemMonitor, get_system_status
from actions.proactive         import ProactiveEngine
from actions.background_monitor import (
    add_monitor, remove_monitor, list_monitors, check_all as monitor_check_all,
)
from actions.web_search        import _news as _fetch_news_sync
from memory.config_manager     import (
    get_brief_enabled, get_voice, get_wake_word_enabled, save_wake_word_enabled,
    get_input_device, get_output_device,
)
from core.plugin_loader        import discover_plugins
from core                      import undo as undo_stack
from core                      import confirm as confirm_gate
from core                      import audio_devices
from core.action_loader        import discover_actions
from core.wake_word            import (
    WakeWordDetector, is_ready as wake_is_ready, install_and_download as wake_install,
)

# How long the assistant stays awake with no user speech before it auto-sleeps
# again (wake-word mode only).
WAKE_SLEEP_TIMEOUT = 120.0   # seconds (2 minutes)

def get_base_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent

BASE_DIR        = get_base_dir()
API_CONFIG_PATH = BASE_DIR / "config" / "api_keys.json"
PROMPT_PATH     = BASE_DIR / "core" / "prompt.txt"
VJIT_SKILL_PATH = BASE_DIR / "skills" / "vjit" / "SKILL.md"
VJIT_KEYS_PATH  = BASE_DIR / "skills" / "vjit" / "KEYSTROKES.md"
LIVE_MODEL          = "models/gemini-3.1-flash-live-preview"
CHANNELS            = 1
SEND_SAMPLE_RATE    = 16000 
RECEIVE_SAMPLE_RATE = 24000
CHUNK_SIZE          = 1024

# RMS below which 16-bit PCM is treated as room silence; above _LEVEL_FULL it
# reads as a full-height waveform. Tuned so ordinary speech lands mid-range and
# the bars still move for a quiet talker — language- and device-independent.
_LEVEL_FLOOR = 60.0
_LEVEL_FULL  = 2600.0


def _pcm_level(samples) -> float:
    """Map a block of int16 PCM samples to a 0.0–1.0 loudness level for the HUD
    waveform. Returns 0.0 on empty/invalid input so it can never raise."""
    try:
        if np is None:
            import numpy as _np_mod
            np_mod = _np_mod
        else:
            np_mod = np
        x = np_mod.asarray(samples, dtype=np_mod.float32)
        if x.size == 0:
            return 0.0
        rms = float(np_mod.sqrt(np_mod.mean(x * x)))
    except Exception:
        return 0.0
    if rms <= _LEVEL_FLOOR:
        return 0.0
    return min(1.0, (rms - _LEVEL_FLOOR) / (_LEVEL_FULL - _LEVEL_FLOOR))


def _get_api_key() -> str:
    # The setup screen stores credentials in the OS keyring. Reading the JSON
    # field here made every restart look unconfigured after secure storage
    # correctly removed the legacy plaintext key.
    from memory.config_manager import get_gemini_key

    api_key = get_gemini_key()
    if not api_key:
        raise RuntimeError(
            "Gemini API key is missing from secure storage. Please enter it in MAX setup."
        )
    return api_key.strip()


def _load_system_prompt() -> str:
    try:
        prompt = PROMPT_PATH.read_text(encoding="utf-8")
    except Exception as exc:
        print(f"[MAX] System prompt unavailable; using minimal safe fallback: {exc}")
        prompt = (
            "You are MAX, a friendly and capable technical assistant. "
            "Be honest about evidence and available tools. Follow explicit user intent. "
            "When asked to type, insert only the requested text and do not press Enter, "
            "submit, send, search, or execute unless separately requested."
        )

    # VJIT is a prompt-defined skill that uses the existing computer_control
    # tool. Load its instructions here because the generic SkillLoader is not
    # part of main.py's live session path.
    vjit_sections = []
    for label, path in (("VJIT skill", VJIT_SKILL_PATH), ("VJIT keystroke guide", VJIT_KEYS_PATH)):
        try:
            content = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if content:
            vjit_sections.append(f"## {label}\n\n{content}")

    if vjit_sections:
        prompt += "\n\n# Additional skills\n\n" + "\n\n".join(vjit_sections)
    return prompt

_CTRL_RE = re.compile(r"<ctrl\d+>", re.IGNORECASE)

def _clean_transcript(text: str) -> str:    
    text = _CTRL_RE.sub("", text)
    text = re.sub(r"[\x00-\x08\x0b-\x1f]", "", text)
    return text.strip()

TOOL_DECLARATIONS = [
    # ── Inline tools ─────────────────────────────────────────────────────────
    # These stay here (rather than in an actions/*.py TOOL dict) because their
    # handling is woven into live-session state — vision capture/injection,
    # camera stream, the monitor engine, and shutdown. All other
    # tools live in their own action file and are auto-discovered by
    # core.action_loader (see MaxLive.__init__).
    {
        "name": "system_status",
        "description": (
            "Returns real-time system metrics: CPU usage, RAM, GPU load, CPU temperature, "
            "uptime, and process count. Use when the user asks about computer performance, "
            "temperature, memory, or resource usage."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {},
        }
    },
    {
        "name": "laya_status",
        "description": "Reports LAYA's real runtime mode, neural/fallback decision counts, latency metrics, and which LAYA components are connected to live MAX execution.",
        "parameters": {"type": "OBJECT", "properties": {}, "required": []},
    },
    {
        "name": "screen_process",
        "description": (
            "Captures the screen or webcam image and lets you analyze it. "
            "Call when user asks what is on screen, what you see, look at camera, analyze my screen, etc. "
            "You have NO visual ability without this tool. "
            "After the image is captured it is sent directly to you — describe what you see and answer the user's question. "
            "When using camera: the live view stays open until user says close it or calls close_camera."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "angle": {"type": "STRING", "description": "'screen' to capture display, 'camera' for webcam. Default: 'screen'"},
                "text":  {"type": "STRING", "description": "The question or instruction about the captured image"}
            },
            "required": ["text"]
        }
    },
    {
        "name": "close_camera",
        "description": (
            "Closes the live camera view shown on screen. "
            "Call when the user says (in ANY language): close camera, stop camera, "
            "turn off camera, that's creepy, etc."
        ),
        "parameters": {"type": "OBJECT", "properties": {}, "required": []}
    },
    {
        "name": "manage_monitor",
        "description": (
            "Add, remove, or list background monitoring topics. "
            "MAX checks these topics once a day and alerts the user when there is a new development. "
            "Use 'add' when the user says 'monitor X', 'track X', 'follow X'. "
            "Use 'remove' when the user says 'stop monitoring X'. "
            "Use 'list' when the user asks what is being monitored. "
            "Do NOT add crypto, financial, or trading topics."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action": {
                    "type":        "STRING",
                    "description": "add | remove | list",
                },
                "topic": {
                    "type":        "STRING",
                    "description": "Topic to monitor or stop monitoring (e.g. 'space exploration', 'AI news')",
                },
            },
            "required": ["action"],
        },
    },
    {
        "name": "shutdown_max",
        "description": (
            "Shuts down the assistant completely. "
            "Call this when the user expresses intent to end the conversation, "
            "close the assistant, say goodbye, or stop MAX. "
            "The user can say this in ANY language."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {},
        }
    },
    {
        "name": "save_memory",
        "description": (
            "Save an important personal fact about the user to long-term memory. "
            "Call this only when the user explicitly asks MAX to remember the fact. "
            "With MAX_FULL_ACCESS=1, this saves immediately after the user explicitly asks. "
            "Do NOT call for: weather, reminders, searches, or one-time commands. "
            "Values must be in English regardless of the conversation language."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "category": {
                    "type": "STRING",
                    "description": (
                        "identity — name, age, birthday, city, job, language, nationality | "
                        "preferences — favorite food/color/music/film/game/sport, hobbies | "
                        "projects — active projects, goals, things being built | "
                        "relationships — friends, family, partner, colleagues | "
                        "wishes — future plans, things to buy, travel dreams | "
                        "notes — habits, schedule, anything else worth remembering"
                    )
                },
                "key":   {"type": "STRING", "description": "Short snake_case key (e.g. name, favorite_food, sister_name)"},
                "value": {"type": "STRING", "description": "Concise value in English (e.g. Nani, pizza, older sister)"},
            },
            "required": ["category", "key", "value"]
        }
    },
    {
        "name": "recall_memory",
        "description": (
            "Look up a fact you have stored about the user but which is NOT in "
            "the memory block of your system prompt. "
            "The prompt lists the keys it did not have room for under "
            "'[ALSO REMEMBERED]' — if the user asks about anything named there, "
            "call this FIRST. "
            "Also call it before saying you do not know something personal, and "
            "when the user asks what you remember about them (leave query empty "
            "for everything). "
            "This is a local file search: it is instant and costs nothing."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {
                    "type": "STRING",
                    "description": (
                        "Keyword to search for — a name, a topic, a category "
                        "(e.g. 'ayse', 'coffee', 'projects'). "
                        "Leave empty to list everything stored."
                    ),
                },
            },
            "required": [],
        },
    },
    {
        "name": "undo",
        "description": (
            "Reverse the last change YOU made to this computer — a file you "
            "moved, renamed, created or wrote, or a setting you changed such as "
            "volume, brightness, dark mode or WiFi. "
            "Call this whenever the user says undo, revert, take it back, put it "
            "back, cancel that, or tells you that you did the wrong thing, in ANY "
            "language. "
            "Use action='list' when they ask what can be undone. "
            "This only covers your own actions — it is not the Ctrl+Z of whatever "
            "application is on screen (that is computer_settings with action 'undo')."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action": {
                    "type": "STRING",
                    "description": "undo (default) — reverse the last change | list — show what can be undone",
                },
            },
            "required": [],
        },
    },
]

class _ReconnectSignal(Exception):
    """Raised inside the session TaskGroup to force a clean, voluntary reconnect
    (e.g. the user picked a new voice — the voice is fixed at connect time, so
    the session must be rebuilt).

    Carries `keep_context`: True for an ordinary rebuild, where the stored
    resumption handle is replayed and the conversation continues; False when the
    new session must genuinely start clean (see the voice-change note in
    _on_voice_change)."""

    def __init__(self, keep_context: bool = True):
        super().__init__()
        self.keep_context = keep_context


def _is_reconnect_signal(exc: BaseException) -> bool:
    """True if `exc` is a _ReconnectSignal, or a(n) (Base)ExceptionGroup that
    wraps one — TaskGroup bundles child exceptions into a group."""
    if isinstance(exc, _ReconnectSignal):
        return True
    if isinstance(exc, BaseExceptionGroup):
        return any(_is_reconnect_signal(sub) for sub in exc.exceptions)
    return False


def _keep_context_of(exc: BaseException) -> bool:
    """Read `keep_context` off a reconnect signal, unwrapping the group the
    TaskGroup put it in. Defaults to True: an unexpected shape must not silently
    wipe the conversation."""
    if isinstance(exc, _ReconnectSignal):
        return getattr(exc, "keep_context", True)
    if isinstance(exc, BaseExceptionGroup):
        for sub in exc.exceptions:
            if _is_reconnect_signal(sub):
                return _keep_context_of(sub)
    return True


class MaxLive:
    def __init__(self, ui: MAXUI):
        # Load audio and Gemini SDKs only after the HUD is visible and the user
        # has completed API-key setup. These imports dominate cold startup.
        global sd, np, genai, types
        import sounddevice as sd
        import numpy as np
        from google import genai
        from google.genai import types
        global FreefallGatewayAdapter, LiveGatewayAdapter, ExecutionGateway, RiskLevel
        from core.freefall_runtime import FreefallControlClient, FreefallGatewayAdapter
        from core.live_gateway import LiveGatewayAdapter
        from core.gateway import ExecutionGateway
        from core.computer.router import ComputerProviderRouter
        from core.contracts import RiskLevel
        from core.reflex.triage import ReflexTriage
        from core.access_mode import full_access_enabled
        from core.kill_switch import WatchdogHotkeyListener

        self.ui             = ui
        self._asst_name     = "MAX"   # updated each session from config
        self.session              = None
        self.audio_in_queue       = None
        self.out_queue            = None
        self._loop                = None
        self._bg_tasks: set[asyncio.Task[Any]] = set()
        self._is_speaking         = False
        self._speaking_lock       = threading.Lock()
        self._phone_active        = False   # True while phone mic is streaming; pauses PC mic
        self._pending_vision       = None    # (img_bytes, mime_type, question, angle) to inject after tool response
        self._vision_cam_active    = False   # True if camera was opened for vision → auto-close after response
        self._vision_close_pending = False   # True after vision injected; next turn_complete closes camera
        self._vision_last_time     = 0.0     # monotonic time of last screen_process call (cooldown guard)
        self._vision_busy          = False   # True while a vision capture/inject cycle is in flight
        self._interrupted          = False   # True while draining audio after user interrupt
        self._active_tool_task: asyncio.Task | None = None
        self._emergency_hotkey = WatchdogHotkeyListener(on_trigger=self._emergency_stop)
        self._current_speech_text: str = ""    # Live transcript of what MAX is currently speaking
        self._last_completed_speech: str = ""  # Last completed turn spoken by MAX
        self._pending_text_commands: list[str] = []
        self._task_state_db = None
        self._triage = ReflexTriage()
        from core.type_only import TypeOnlyGuard
        self._type_only_guard = TypeOnlyGuard()
        self._reconnect_event: asyncio.Event | None = None
        self._reconnect_keep = True   # False → next rebuild drops the resumption handle

        # ── Session resumption ─────────────────────────────────────────
        # The server issues a resumption handle every few seconds and reissues
        # it as the conversation moves on. Before this, session_resumption was
        # switched ON in the config and the update was never read, so the handle
        # was thrown away and EVERY reconnect — a dropped packet, a voice change,
        # switching microphone — started an empty session. "Unlimited sessions"
        # leaked through exactly this hole.
        #
        # Deliberately in RAM only, never written to disk. Persisting it would
        # make a fresh launch continue yesterday's conversation, which sounds
        # appealing but breaks the session-summary flow: _save_session_summary
        # runs at shutdown and the morning briefing pops it the next day. A
        # conversation that never ends never produces a summary, and the
        # "yesterday we talked about…" line silently disappears.
        self._resume_handle: str | None = None
        self._turn_done_event: asyncio.Event | None = None
        self._dashboard     = None
        self._briefing_sent    = False          # morning briefing fires once per process
        self._sys_monitor      = SystemMonitor()  # persistent cooldown state
        self._proactive        = ProactiveEngine()
        self._last_user_speech = time.monotonic()  # updated on every user utterance
        self._session_log: list[str] = []          # conversation turns for end-of-session summary

        self._enhanced_live = True  # proactive audio; auto-disabled if the server rejects it

        _base_dir = Path(__file__).resolve().parent
        from core.budget import BudgetLedger
        try:
            _budget_config = json.loads((_base_dir / "config" / "api_keys.json").read_text(encoding="utf-8"))
        except Exception:
            _budget_config = {}
        self._budget = BudgetLedger(
            _base_dir / "memory" / "api_budget.json",
            monthly_cap_usd=_budget_config.get("monthly_budget_usd", 0),
            input_usd_per_million=_budget_config.get("input_usd_per_million", 0),
            output_usd_per_million=_budget_config.get("output_usd_per_million", 0),
        )
        _inline_names = {t["name"] for t in TOOL_DECLARATIONS}

        # File-backed tools: every actions/*.py with a TOOL dict, discovered the
        # same way plugins are. Reserved names = the inline tools above, so an
        # action can never shadow one.
        self._action_registry = discover_actions(
            actions_dir=_base_dir / "actions",
            reserved_names=_inline_names,
            logger=lambda msg: print(f"[Actions] {msg}"),
        )

        # Plugins must not collide with either an inline tool or a discovered action.
        _core_names = _inline_names | self._action_registry.names()
        self._plugin_registry = discover_plugins(
            plugins_dir=_base_dir / "plugins",
            core_tool_names=_core_names,
            logger=lambda msg: (print(f"[Plugins] {msg}"), self.ui.write_log(f"SYS: {msg}")),
        )
        self.ui.get_plugins = self._plugin_registry.list_for_ui
        self.ui.get_plugin_settings = self._plugin_registry.settings_schemas  # ⚙ settings tab
        self.ui.request_say = self.plugin_say   # plugins: mid-task speech channel

        # Freefall is connected directly through its local owner-only control
        # endpoint; MAX does not start or use an MCP server.
        self._execution_gateway = ExecutionGateway(full_access=full_access_enabled())
        self._computer_router = ComputerProviderRouter()
        self._freefall_adapter = FreefallGatewayAdapter(
            FreefallControlClient(),
            self._execution_gateway,
            confirm_request=self._request_execution_confirmation,
            computer_router=self._computer_router,
        )
        self._live_gateway = LiveGatewayAdapter(
            self._execution_gateway,
            confirm_request=self._request_execution_confirmation,
            computer_router=self._computer_router,
        )
        self._live_gateway.register_action_registry(
            self._action_registry,
            lambda: {"player": self.ui, "speak": self.speak,
                     "response": None, "session_memory": None},
        )
        self._live_gateway.register_plugin_registry(
            self._plugin_registry,
            lambda: {"player": self.ui, "session_memory": None},
        )
        self._live_gateway.register_handler(
            "save_memory", self._save_memory_gateway_handler, RiskLevel.MEDIUM,
        )
        self._register_inline_gateway_handlers()
        self._tool_catalog = self._build_tool_catalog()

        self.ui.get_dashboard_snapshot = self._dashboard_snapshot

        # ── Wake word ────────────────────────────────────────────────────────
        # _awake gates the mic (see _listen_audio) and the background speakers.
        # It is True whenever wake word is OFF, so default behaviour is unchanged.
        self._wake_enabled     = get_wake_word_enabled()
        self._awake            = not self._wake_enabled
        self._wake_detector: WakeWordDetector | None = None
        self._wake_sleep_timeout = WAKE_SLEEP_TIMEOUT
        # UI control surface for the Wake Word settings section.
        self.ui.wake_is_ready    = wake_is_ready          # () -> bool
        self.ui.wake_get_state   = self._wake_state       # () -> dict
        self.ui.on_wake_toggle   = self._ui_wake_toggle   # (enable: bool) -> str
        self.ui.on_wake_manual   = self._ui_wake_manual   # () -> toggle awake/asleep
        self.ui.on_wake_install  = self._ui_wake_install  # () -> (ok, msg)

        # Wire UI event callbacks last, after all state and services are initialized
        self.ui.on_text_command        = self._on_text_command
        self.ui.on_mic_toggle          = self._on_mic_toggle
        self.ui.on_remote_clicked      = self._make_remote_key
        self.ui.on_interrupt           = self.interrupt
        self.ui.on_voice_change        = self._on_voice_change
        self.ui.on_audio_device_change = self._on_audio_device_change
        self._emergency_hotkey.start()

    @staticmethod
    def _request_execution_confirmation(name: str, detail: str, run) -> str:
        if confirm_gate.pending_title():
            return "A MAX confirmation is already pending. Resolve it before requesting another."
        return confirm_gate.request(
            key=f"gateway:{name}",
            title=f"Approve capability: {name}",
            detail=detail,
            run=lambda: (run(), "Capability finished")[1],
        )

    def _build_tool_catalog(self):
        from core.tool_catalog import UnifiedToolCatalog

        return UnifiedToolCatalog.build(
            inline_declarations=TOOL_DECLARATIONS,
            action_registry=self._action_registry,
            plugin_registry=self._plugin_registry,
            freefall_adapter=self._freefall_adapter,
            policy=self._execution_gateway._policy,
        )

    @staticmethod
    def _save_memory_gateway_handler(_name: str, args: dict) -> dict:
        category = str(args.get("category", "notes")).strip()
        key = str(args.get("key", "")).strip()
        value = str(args.get("value", "")).strip()
        if not category or not key or not value:
            return {"error": "Memory category, key, and value are required."}
        try:
            memory = update_memory({category: {key: {"value": value}}})
        except (ValueError, PermissionError) as exc:
            return {"verified": False, "error": str(exc)}
        saved = (memory.get(category, {}).get(key, {}).get("value") == value)
        return {"verified": saved, "category": category, "key": key}

    def _register_inline_gateway_handlers(self) -> None:
        self._live_gateway.register_handler(
            "laya_status", self._laya_status_gateway_handler, RiskLevel.LOW,
        )
        self._live_gateway.register_handler(
            "recall_memory", self._recall_memory_gateway_handler, RiskLevel.LOW,
        )
        self._live_gateway.register_handler(
            "system_status", self._system_status_gateway_handler, RiskLevel.LOW,
        )
        self._live_gateway.register_handler(
            "screen_process", self._screen_gateway_handler, RiskLevel.MEDIUM,
            provider="native_screen_capture",
        )
        self._live_gateway.register_handler(
            "close_camera", self._close_camera_gateway_handler, RiskLevel.LOW,
        )
        self._live_gateway.register_handler(
            "manage_monitor", self._manage_monitor_gateway_handler, RiskLevel.MEDIUM,
        )
        self._live_gateway.register_handler(
            "undo", self._undo_gateway_handler, RiskLevel.HIGH,
        )
        self._live_gateway.register_handler(
            "shutdown_max", self._shutdown_gateway_handler, RiskLevel.HIGH,
        )

    @staticmethod
    def _recall_memory_gateway_handler(_name: str, args: dict) -> dict:
        return {"verified": True, "result": search_memory(args.get("query", ""), limit=8)}

    def _laya_status_gateway_handler(self, _name: str, _args: dict) -> dict:
        engine = self._triage.engine
        status_payload = engine.status_dict()
        return {
            "verified": True,
            **status_payload,
            "live_components": {
                "priority_triage": "connected to persistent tool-task priority records",
                "deterministic_guardrails": "not wired into the active gateway",
                "browser_orchestrator": "dormant; browser_control uses its existing Playwright/Firecrawl executor",
            },
        }

    @staticmethod
    def _system_status_gateway_handler(_name: str, _args: dict) -> dict:
        return {"verified": True, "result": get_system_status()}

    def _screen_gateway_handler(self, _name: str, args: dict) -> dict:
        from actions.screen_processor import _capture_camera, _capture_screen

        now = time.monotonic()
        if self._vision_busy or (now - self._vision_last_time) < 4.0:
            return {"error": "Vision is still processing the previous request."}
        self._vision_busy = True
        self._vision_last_time = now
        angle = str(args.get("angle", "screen")).lower()
        user_text = str(args.get("text", "What do you see?"))
        try:
            if angle == "camera":
                image_bytes, mime_type = _capture_camera()
                self.ui.start_camera_stream()
                self._vision_cam_active = True
                mode = "camera"
            else:
                image_bytes, mime_type = _capture_screen()
                mode = "screen"
        except Exception:
            self._vision_busy = False
            raise
        self._pending_vision = (image_bytes, mime_type, user_text, angle)
        return {
            "verified": bool(image_bytes),
            "capture": mode,
            "bytes": len(image_bytes),
            "instruction": "The captured frame will be sent in the next live message.",
        }

    def _close_camera_gateway_handler(self, _name: str, _args: dict) -> dict:
        self.ui.stop_camera_stream()
        self._vision_cam_active = False
        return {"verified": True, "camera": "closed"}

    @staticmethod
    def _manage_monitor_gateway_handler(_name: str, args: dict) -> dict:
        action = str(args.get("action", "")).lower().strip()
        topic = str(args.get("topic", "")).strip()
        if action == "list":
            return {"verified": True, "topics": list_monitors()}
        if not topic or action not in {"add", "remove"}:
            return {"error": "Specify action (add/remove/list) and a topic."}
        if action == "add":
            result = add_monitor(topic)
            verified = topic in list_monitors()
        else:
            result = remove_monitor(topic)
            verified = topic not in list_monitors()
        return {"verified": verified, "result": result, "topic": topic}

    @staticmethod
    def _undo_gateway_handler(_name: str, args: dict) -> dict:
        if str(args.get("action", "")).lower().strip() == "list":
            return {"verified": True, "history": undo_stack.history()}
        return {"result": undo_stack.undo_last()}

    def _shutdown_gateway_handler(self, _name: str, _args: dict) -> dict:
        if self._loop is None or self._loop.is_closed():
            return {"error": "MAX shutdown is unavailable because its event loop is not running."}
        asyncio.run_coroutine_threadsafe(self._shutdown_after_approval(), self._loop)
        return {"verified": True, "result": "MAX shutdown was scheduled."}

    async def _shutdown_after_approval(self) -> None:
        await self._save_session_summary()
        if self.session:
            try:
                await self.session.send_client_content(
                    turns={"role": "user", "parts": [{"text": "Say a brief natural goodbye to the user."}]},
                    turn_complete=True,
                )
            except Exception:
                pass
        await asyncio.sleep(1.5)
        self.shutdown_cleanup()
        _os._exit(0)

    def _spawn_bg_task(self, coro) -> asyncio.Task[Any]:
        """Schedule a background coroutine with a strong reference and auto-discard."""
        task = asyncio.create_task(coro)
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)
        return task

    def shutdown_cleanup(self) -> None:
        """Release background workers, hotkeys, camera, and state DB cleanly."""
        try:
            self._emergency_hotkey.stop()
        except Exception:
            pass
        try:
            loop = self._loop
            tasks = [t for t in list(self._bg_tasks) if not t.done()]
            if tasks:
                def _cancel_tasks() -> None:
                    for task in tasks:
                        if not task.done():
                            task.cancel()

                if loop is not None and not loop.is_closed():
                    loop.call_soon_threadsafe(_cancel_tasks)
                else:
                    _cancel_tasks()
        except Exception:
            pass
        try:
            self.ui.stop_camera_stream()
        except Exception:
            pass
        try:
            if self._wake_detector is not None:
                self._wake_detector.stop()
        except Exception:
            pass
        try:
            if self._execution_gateway is not None:
                self._execution_gateway.shutdown()
        except Exception:
            pass
        try:
            if self._task_state_db is not None:
                self._task_state_db.close()
                self._task_state_db = None
        except Exception:
            pass

    def _emergency_stop(self) -> None:
        """Local emergency path: disarm actions, then run the normal stop path."""
        from core.kill_switch import trigger_kill_switch
        trigger_kill_switch("Local emergency hotkey activated")
        self.interrupt()

    def _dashboard_snapshot(self) -> dict:
        catalog = getattr(self, "_tool_catalog", None)
        if catalog is None:
            catalog = self._build_tool_catalog()
            self._tool_catalog = catalog
        ff = self._freefall_adapter.status_snapshot(probe_live=False)
        laya = self._triage.engine.status_dict()
        browser_spec = catalog.get("browser_control")
        comp_spec = catalog.get("computer_control")
        non_ff_avail = sum(
            1 for s in catalog.available_specs() if not s.name.startswith("freefall_")
        )
        ff_avail = len(ff.get("capabilities_available", []))
        voice_state = (
            "Muted" if getattr(self.ui, "muted", False)
            else "Sleeping" if (self._wake_enabled and not self._awake)
            else "Speaking" if self._is_speaking
            else "Listening"
        )
        return {
            "tools": non_ff_avail + ff_avail,
            "tools_total": len(catalog.all_specs()),
            "ai": "Connected" if self.session is not None else "Standby",
            "voice": voice_state,
            "browser": "Available" if (browser_spec and browser_spec.available) else "Unavailable",
            "computer": "Available" if (comp_spec and comp_spec.available) else "Unavailable",
            "memory": "Ready",
            "reminders": "Active",
            "laya": str(laya.get("mode", "fallback")).title(),
            "freefall": "Connected" if ff.get("service_running") else "Disconnected",
        }

    # ── Wake word: state machine ─────────────────────────────────────────────

    def _wake_state(self) -> dict:
        # A loaded, running detector is definitively ready; otherwise fall back
        # to the cheap on-disk model-file check (no Model construction).
        ready = bool(self._wake_detector and self._wake_detector.ready) or wake_is_ready()
        return {"enabled": self._wake_enabled, "awake": self._awake, "ready": ready}

    def _ensure_wake_detector(self) -> bool:
        """Load the detector once (model loads on first start). Idempotent."""
        if self._wake_detector is None:
            self._wake_detector = WakeWordDetector(
                on_detect=self._on_wake_detected,
                logger=lambda m: (print(f"[Wake] {m}"), self.ui.write_log(f"SYS: {m}")),
            )
        if not self._wake_detector.ready:
            return self._wake_detector.start()
        return True

    def _on_wake_detected(self) -> None:
        """Called from the detector thread when 'Hey MAX' is heard."""
        self.wake(reason="wake word")

    def wake(self, reason: str = "wake word") -> None:
        if self._awake:
            return
        self._awake = True
        self._last_user_speech = time.monotonic()   # start the auto-sleep clock now
        if not self.ui.muted:
            self.ui.set_state("LISTENING")
        self.ui.write_log(f"SYS: Awake — {reason}.")

    def sleep(self, reason: str = "timeout") -> None:
        if not self._awake:
            return
        self._awake = False
        self.set_speaking(False)
        self.ui.set_state("SLEEPING")
        self.ui.write_log(f"SYS: Sleeping — {reason}. Say 'Hey MAX' to wake me.")

    async def _run_sleep_watch(self) -> None:
        """Auto-sleep after the configured silence window (wake-word mode only)."""
        while True:
            await asyncio.sleep(5)
            if not self._wake_enabled or not self._awake:
                continue
            with self._speaking_lock:
                speaking = self._is_speaking
            if speaking:
                continue
            if (time.monotonic() - self._last_user_speech) > self._wake_sleep_timeout:
                self.sleep(reason="no speech for 2 minutes")

    # ── Wake word: UI callbacks (called from the Qt thread) ──────────────────

    def _ui_wake_toggle(self, enable: bool) -> str:
        """Enable/disable wake word from the settings UI. Returns a status token:
        'enabled' | 'disabled' | 'need_download'."""
        if enable:
            if not wake_is_ready():
                return "need_download"
            self._wake_enabled = True
            save_wake_word_enabled(True)
            self._ensure_wake_detector()
            self.sleep(reason="wake word enabled")
            return "enabled"
        else:
            self._wake_enabled = False
            save_wake_word_enabled(False)
            self.wake(reason="wake word disabled")
            return "disabled"

    def _ui_wake_manual(self) -> None:
        """Manual sleep/wake button in the UI."""
        if not self._wake_enabled:
            return
        if self._awake:
            self.sleep(reason="you tapped sleep")
        else:
            self.wake(reason="you tapped wake")

    def _ui_wake_install(self) -> tuple[bool, str]:
        """Download openwakeword + the model (runs in a UI worker thread)."""
        return wake_install(logger=lambda m: self.ui.write_log(f"SYS: {m}"))

    def plugin_say(self, instruction: str) -> None:
        """
        Thread-safe speech channel for plugins: lets a plugin ask MAX to
        say something short WHILE its run() is still executing (plugins block
        their executor thread, so they can't speak through the tool response
        until they finish). The instruction is injected into the Live session
        exactly like a proactive check-in; Gemini phrases it naturally in the
        user's language. Silently a no-op when no session is connected.
        """
        loop = getattr(self, "_loop", None)
        if not loop or not self.session:
            return

        async def _say():
            try:
                await self.session.send_client_content(
                    turns={"role": "user", "parts": [{"text": instruction}]},
                    turn_complete=True,
                )
            except Exception as e:
                print(f"[PluginSay] {e}")

        try:
            asyncio.run_coroutine_threadsafe(_say(), loop)
        except Exception as e:
            print(f"[PluginSay] {e}")

    def request_reconnect(self, keep_context: bool = True, reason: str = ""):
        """Thread-safe: ask the run loop to tear down and rebuild the Live
        session. Called from the Qt thread. No-op until the async loop and
        reconnect event exist.

        `keep_context=False` drops the resumption handle so the new session
        starts empty — only for changes the server cannot apply to a resumed
        session."""
        loop = getattr(self, "_loop", None)
        ev   = self._reconnect_event
        self._reconnect_keep   = keep_context
        self._reconnect_reason = reason
        if loop and ev is not None:
            loop.call_soon_threadsafe(ev.set)

    def _on_voice_change(self):
        """Voice picker applied.

        The voice is baked into the session at connect time, so a rebuild is
        required. It is rebuilt WITHOUT the resumption handle on purpose:
        resuming restores the server's own session state, and the safe reading
        is that it restores the voice with it — which would make the picker
        appear to do nothing. Losing context here is acceptable because changing
        voice is a deliberate, rare act; losing it on a dropped packet was not."""
        self.request_reconnect(keep_context=False, reason="new voice")

    def _on_audio_device_change(self):
        """Microphone or speaker changed. Both streams are opened inside the
        session TaskGroup, so they can only be re-opened by rebuilding it —
        but the conversation is kept, which is the whole reason resumption
        landed before this feature did."""
        self.request_reconnect(keep_context=True, reason="audio device")

    async def _watch_reconnect(self):
        """Session-scoped task: when a voluntary reconnect is requested, raise a
        signal that unwinds the TaskGroup so the run loop rebuilds the session."""
        assert self._reconnect_event is not None
        await self._reconnect_event.wait()
        self._reconnect_event.clear()
        keep   = self._reconnect_keep
        reason = getattr(self, "_reconnect_reason", "") or "settings"
        self.ui.write_log(
            f"SYS: Applying {reason} — reconnecting"
            + ("..." if keep else " (starting a fresh conversation)...")
        )
        raise _ReconnectSignal(keep_context=keep)

    def _make_remote_key(self):
        """Called from Qt main thread when user presses Remote Control."""
        if self._dashboard is None:
            self.ui.write_log(
                "SYS: Dashboard unavailable. "
                "Run: pip install fastapi \"uvicorn[standard]\" cryptography"
            )
            return None
        key    = self._dashboard.new_key()
        url    = self._dashboard.get_url()
        manual = self._dashboard.get_manual_url()
        return url, key, f"{url}/auto-login?key={key}", manual

    def _on_mic_toggle(self, muted: bool):
        if not muted and not self._awake:
            self.wake(reason="microphone turned on")

    def _on_text_command(self, text: str):
        self._interrupted = False
        self._type_only_guard.observe_user_text(text)
        # A typed message is an explicit direct interaction: wake MAX immediately
        if self._wake_enabled and not self._awake:
            self.wake(reason="text message")

        if not self._loop or self._loop.is_closed() or not self.session:
            self._pending_text_commands.append(text)
            self.ui.write_log("SYS: Connecting to MAX... command queued.")
            return

        try:
            asyncio.run_coroutine_threadsafe(
                self.session.send_client_content(
                    turns={"role": "user", "parts": [{"text": text}]},
                    turn_complete=True
                ),
                self._loop
            )
        except RuntimeError:
            self._pending_text_commands.append(text)
            self.ui.write_log("SYS: Connecting to MAX... command queued.")

    def set_speaking(self, value: bool):
        with self._speaking_lock:
            self._is_speaking = value
        if value:
            self.ui.set_state("SPEAKING")
        elif not self.ui.muted:
            self.ui.set_state("LISTENING")

    def interrupt(self) -> None:
        """Interrupt speech and cancel active or queued assistant work."""
        self._interrupted = True
        self._pending_text_commands.clear()
        confirm_gate.resolve(False)
        try:
            from actions.computer_control import release_held_input
            release_held_input()
        except Exception as exc:
            self.ui.write_log(f"SYS: Could not release desktop input: {exc}")
        gateway = getattr(self, "_execution_gateway", None)
        if gateway is not None:
            cancelled = gateway.cancel_pending()
            if cancelled:
                self.ui.write_log(f"SYS: Cancelled {cancelled} queued action(s).")
        q = self.audio_in_queue
        if q:
            drained = 0
            while True:
                try:
                    q.get_nowait()
                    drained += 1
                except Exception:
                    break
            if drained:
                print(f"[MAX] ✋ Interrupted — {drained} audio chunks discarded")
        self.set_speaking(False)
        loop = self._loop
        if loop and not loop.is_closed():
            loop.call_soon_threadsafe(self._interrupt_on_loop)
        self.ui.write_log("SYS: Stopping current response and active task...")

    def _interrupt_on_loop(self) -> None:
        """Send the Live interruption and stop Freefall without blocking Qt."""
        if self._turn_done_event:
            self._turn_done_event.clear()
        active = self._active_tool_task
        if active is not None and not active.done():
            active.cancel()

        async def stop_live_response() -> None:
            session = self.session
            if session is not None:
                try:
                    # Gemini Live treats activity start as a barge-in signal.
                    await session.send_realtime_input(activity_start=types.ActivityStart())
                    await asyncio.sleep(0.03)
                    await session.send_realtime_input(activity_end=types.ActivityEnd())
                except Exception as exc:
                    self.ui.write_log(f"SYS: Live interruption signal failed: {exc}")

        async def stop_freefall() -> None:
            adapter = getattr(self, "_freefall_adapter", None)
            if adapter is not None:
                try:
                    # The local control client no longer serializes requests,
                    # so stop can reach Freefall while another call is pending.
                    await asyncio.get_running_loop().run_in_executor(
                        None, lambda: adapter.client.call("stop", timeout=2.0),
                    )
                except Exception as exc:
                    self.ui.write_log(f"SYS: Freefall stop unavailable: {exc}")

        async def stop_everything() -> None:
            await asyncio.gather(stop_live_response(), stop_freefall())
            self.ui.write_log("SYS: Assistant work interrupted.")

        self._spawn_bg_task(stop_everything())

    def drain_audio(self) -> int:
        """Drain queued audio playback chunks so speech cuts off immediately without breaking the next turn."""
        q = self.audio_in_queue
        drained = 0
        if q:
            while True:
                try:
                    q.get_nowait()
                    drained += 1
                except Exception:
                    break
            if drained:
                print(f"[MAX] ⏰ Reminder cut-in — {drained} audio chunks drained")
        self.set_speaking(False)
        if self._turn_done_event:
            self._turn_done_event.clear()
        return drained

    def speak(self, text: str):
        if not self._loop or self._loop.is_closed() or not self.session:
            return
        try:
            asyncio.run_coroutine_threadsafe(
                self.session.send_client_content(
                    turns={"role": "user", "parts": [{"text": text}]},
                    turn_complete=True
                ),
                self._loop
            )
        except RuntimeError:
            pass

    def speak_error(self, tool_name: str, error: object):
        short = str(error)[:120]
        self.ui.write_log(f"ERR: {tool_name} — {short}")
        self.speak(f"Sir, {tool_name} encountered an error. {short}")

    def _build_config(self) -> "types.LiveConnectConfig":
        # Load customization from config
        try:
            _cfg = json.loads(API_CONFIG_PATH.read_text(encoding="utf-8"))
            self._asst_name = (_cfg.get("assistant_name") or "MAX").strip()
            _user_name = (_cfg.get("user_name") or "").strip()
        except Exception:
            self._asst_name = "MAX"
            _user_name = ""

        from core.memory.token_budget import TokenBudgetCompressor

        self._tool_catalog = self._build_tool_catalog()
        memory     = load_memory()
        mem_str    = TokenBudgetCompressor(max_budget=900).compress(
            format_memory_for_prompt(memory)
        )
        sys_prompt = _load_system_prompt()

        now      = datetime.now()
        time_str = now.strftime("%A, %B %d, %Y — %I:%M %p")
        time_ctx = (
            f"[CURRENT DATE & TIME]\n"
            f"Right now it is: {time_str}\n"
            f"Use this to calculate exact times for reminders.\n\n"
        )

        # Identity injection — overrides any hardcoded name in prompt.txt
        _addr = (f"ADDRESS: Always call the user '{_user_name}'."
                 if _user_name
                 else "ADDRESS: Address the user with the ordinary respectful form "
                      "for a superior in the language you are currently speaking — "
                      "\"sir\" in English, its everyday equivalent in any other "
                      "language. Never an archaic or aristocratic form, and never "
                      "the form from a different language than the one you are "
                      "speaking in this sentence.")
        identity_ctx = (
            f"[IDENTITY]\n"
            f"Your name is {self._asst_name}. "
            f"Always refer to yourself as {self._asst_name}.\n"
            f"{_addr}\n\n"
        )

        parts = [time_ctx, identity_ctx]
        if mem_str:
            parts.append(mem_str)
        parts.append(sys_prompt)

        cfg = dict(
            response_modalities=["AUDIO"],
            output_audio_transcription={},
            input_audio_transcription={},
            system_instruction="\n".join(parts),
            tools=[{"function_declarations": self._tool_catalog.declarations(include_unavailable=False)}],
            # Hand back the handle captured from the last session_resumption
            # update. `handle=None` is exactly the old behaviour (ask for
            # handles, start fresh), so the first connect of a run is unchanged.
            session_resumption=types.SessionResumptionConfig(
                handle=self._resume_handle
            ),
            # Sliding-window compression: session never dies from a full context
            # window — MAX can stay in one conversation for hours
            context_window_compression=types.ContextWindowCompressionConfig(
                sliding_window=types.SlidingWindow(),
            ),
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=get_voice()
                    )
                )
            ),
        )
        if self._enhanced_live:
            # Proactive audio: MAX stays silent when speech isn't addressed
            # to it (background chatter, talking to someone else in the room).
            # (Affective dialog was dropped: gemini-3.1-flash-live does not
            #  support it, and it never reliably detected tone in practice.
            #  To restore it on a 2.5 native-audio model, add back:
            #  cfg["enable_affective_dialog"] = True )
            cfg["proactivity"] = types.ProactivityConfig(proactive_audio=True)
        return types.LiveConnectConfig(**cfg)

    def _task_state(self):
        if self._task_state_db is None:
            from core.max_infra.state_db import StateDB
            path = Path.home() / ".MAX" / "max_state.db"
            self._task_state_db = StateDB(path)
            self._task_state_db.recover_interrupted_tasks()
        return self._task_state_db

    async def _execute_tool(self, fc) -> "types.FunctionResponse":
        name = fc.name
        args = dict(fc.args or {})
        allowed, args, type_only_reason = self._type_only_guard.authorize(name, args)
        if not allowed:
            return types.FunctionResponse(
                id=fc.id, name=name,
                response={"result": f"TYPE_ONLY blocked the extra action. {type_only_reason}"},
            )
        type_only_action = (
            (name == "computer_control" and str(args.get("action", "")).lower() == "type")
            or (name == "browser_control" and str(args.get("action", "")).lower() == "type")
        )
        if type_only_action:
            self._type_only_guard.mark_typed()
        task_id = str(fc.id or uuid.uuid4())
        task_db = None
        try:
            task_db = self._task_state()
            if task_db.get_task(task_id) is None:
                action_label = str(args.get("action", "")).strip()
                priority_band = int(self._triage.assign_priority(f"{name} {action_label}".strip()))
                task_db.create_task(task_id, name, priority_band=priority_band, payload={"tool": name})
            task_db.update_task_status(task_id, "RUNNING", {"tool": name})
        except Exception as task_error:
            print(f"[MAX] Task history unavailable: {task_error}")

        print(f"[MAX] 🔧 {name} (argument names: {', '.join(sorted(args))})")
        self.ui.set_state("THINKING")

        loop   = asyncio.get_event_loop()
        result = "Done."

        try:
            if self._freefall_adapter.has(name):
                result = await loop.run_in_executor(
                    None,
                    lambda: self._freefall_adapter.execute(name, args, task_id=str(fc.id or "")),
                )

            elif self._live_gateway.has(name):
                # Inline tools, actions, and plugins all share the same policy,
                # approval, verification, and audit path.
                if name == "file_processor" and not args.get("file_path") and self.ui.current_file:
                    args["file_path"] = self.ui.current_file
                result = await loop.run_in_executor(
                    None,
                    lambda: self._live_gateway.execute(name, args, task_id=str(fc.id or "")),
                )

            else:
                result = f"Unknown tool: {name}"

            if task_db is not None:
                if result.startswith("SUCCESS:"):
                    task_status = "COMPLETED"
                elif result.startswith("[CONFIRMATION_PENDING]"):
                    task_status = "WAITING_FOR_USER"
                elif result.startswith(("FAILED:", "ERROR:")):
                    task_status = "FAILED"
                else:
                    task_status = "VERIFYING"
                task_db.update_task_status(task_id, task_status, {"tool": name, "result_prefix": result[:80]})

        except asyncio.CancelledError:
            if task_db is not None:
                try:
                    task_db.update_task_status(task_id, "CANCELLED", {"tool": name, "reason": "interrupted"})
                except Exception:
                    pass
            if not self.ui.muted:
                self.ui.set_state("LISTENING")
            raise

        except Exception as e:
            result = f"Tool '{name}' failed: {e}"
            if task_db is not None:
                try:
                    task_db.update_task_status(task_id, "FAILED", {"tool": name, "error_type": type(e).__name__})
                except Exception:
                    pass
            traceback.print_exc()
            self.speak_error(name, e)

        if not self.ui.muted:
            self.ui.set_state("LISTENING")

        print(f"[MAX] 📤 {name} returned; tool output omitted from console log")
        return types.FunctionResponse(
            id=fc.id, name=name,
            response={"result": result}
        )

    async def _send_realtime(self):
        while True:
            msg = await self.out_queue.get()
            if self._budget.exhausted:
                continue
            # Gemini 3.x Live rejects the old realtime_input.media_chunks field
            # (what `media=...` maps to) and closes the socket with a 1007. Send
            # mic / phone PCM through the new `audio` field instead. Queue items
            # are {"data": <bytes>, "mime_type": <str>} from _listen_audio and
            # the phone relay.
            await self.session.send_realtime_input(
                audio=types.Blob(
                    data=msg["data"],
                    mime_type=msg.get("mime_type", "audio/pcm"),
                )
            )

    async def _listen_audio(self):
        print("[MAX] 🎤 Mic started")
        loop = asyncio.get_event_loop()

        def _enqueue_audio_chunk(q, payload):
            if q is None:
                return
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                pass

        def callback(indata, frames, time_info, status):
            # ── Wake-word gate ───────────────────────────────────────────────
            # While asleep, the mic audio NEVER goes to Gemini (nothing is
            # streamed, so MAX can't respond to speech not addressed to it and
            # nothing leaves the machine). Frames are instead handed to the local
            # detector, which runs its model in ITS OWN thread — the cost here is
            # only a queue push, so the audio path is never slowed. When wake word
            # is off (default) or we're awake, this is a single boolean check.
            if self._wake_enabled and not self._awake:
                det = self._wake_detector
                if det is not None:
                    det.feed(indata)
                return
            with self._speaking_lock:
                max_speaking = self._is_speaking
            if not max_speaking and not self.ui.muted and not self._phone_active:
                data = indata.tobytes()
                try:
                    loop.call_soon_threadsafe(
                        _enqueue_audio_chunk,
                        self.out_queue,
                        {"data": data, "mime_type": "audio/pcm"},
                    )
                except RuntimeError:
                    pass
                # Feed the live mic level to the HUD so the waveform reacts to
                # the user's actual voice while listening. Purely cosmetic — any
                # failure here must never disturb the mic.
                try:
                    self.ui.set_audio_level(_pcm_level(indata))
                except Exception:
                    pass

        try:
            def _open_mic(dev):
                return sd.InputStream(
                    samplerate=SEND_SAMPLE_RATE,
                    channels=CHANNELS,
                    dtype="int16",
                    blocksize=CHUNK_SIZE,
                    device=dev,
                    callback=callback,
                )

            # Which microphone. resolve() returns None for "system default" and
            # for a saved device that is no longer present — so a headset
            # unplugged since the last run falls back to the built-in mic
            # instead of raising on startup and taking the session with it.
            _mic_name = get_input_device()
            _mic_dev  = audio_devices.resolve(_mic_name, "input")
            if _mic_dev is not None:
                print(f"[MAX] 🎤 Input device: {_mic_name}")
            try:
                _mic_stream = _open_mic(_mic_dev)
            except Exception as _e:
                # A device the picker listed but the driver will not open right
                # now — exclusive mode, a webcam already in use, a virtual mic
                # whose source went away. Chosen hardware failing must never
                # mean the assistant cannot hear at all.
                if _mic_dev is None:
                    raise
                print(f"[MAX] ⚠️  Mic '{_mic_name}' failed: {_e} — using default")
                self.ui.write_log(
                    f"SYS: Microphone '{_mic_name}' unavailable — using system default."
                )
                _mic_stream = _open_mic(None)

            with _mic_stream:
                print("[MAX] 🎤 Mic stream open")
                while True:
                    await asyncio.sleep(0.1)
        except Exception as e:
            print(f"[MAX] ❌ Mic: {e}")
            raise

    async def _receive_audio(self):
        print("[MAX] 👂 Recv started")
        out_buf, in_buf = [], []

        try:
            while True:
                async for response in self.session.receive():

                    # ── Session resumption ───────────────────────────────────
                    # The server sends this periodically. `resumable` goes false
                    # while a turn is mid-flight — replaying a handle from that
                    # moment is what the flag exists to prevent — so only
                    # resumable handles are kept. This is three lines and it is
                    # the entire fix for "every reconnect forgets everything".
                    _sru = getattr(response, "session_resumption_update", None)
                    if _sru is not None:
                        if getattr(_sru, "resumable", False) and getattr(_sru, "new_handle", None):
                            if self._resume_handle is None:
                                print("[MAX] 🔗 Session resumption armed")
                            self._resume_handle = _sru.new_handle

                    _raw_audio = response.data
                    if not _raw_audio and response.server_content and response.server_content.model_turn:
                        for p in response.server_content.model_turn.parts:
                            if getattr(p, "inline_data", None) and getattr(p.inline_data, "data", None):
                                _raw_audio = p.inline_data.data
                                break

                    if _raw_audio:
                        if self._interrupted:
                            pass  # discard: interrupted
                        else:
                            if self._turn_done_event and self._turn_done_event.is_set():
                                self._turn_done_event.clear()
                            # Split into ~50 ms chunks so interrupt() stops audio within 50 ms
                            # (24000 Hz × 2 bytes/sample × 0.05 s = 2400 bytes per slice)
                            _audio_data = _raw_audio
                            _SLICE = 2400
                            for _i in range(0, len(_audio_data), _SLICE):
                                self.audio_in_queue.put_nowait(_audio_data[_i : _i + _SLICE])

                    if response.server_content:
                        sc = response.server_content
                        if getattr(sc, "interrupted", False):
                            self._interrupted = False
                            self._current_speech_text = ""
                            out_buf = []
                            self.drain_audio()
                        usage = getattr(sc, "usage_metadata", None) or getattr(response, "usage_metadata", None)
                        if usage:
                            input_count = (getattr(usage, "prompt_token_count", 0)
                                           or getattr(usage, "input_token_count", 0) or 0)
                            output_count = (getattr(usage, "candidates_token_count", 0)
                                            or getattr(usage, "output_token_count", 0) or 0)
                            estimate = self._budget.record(input_count, output_count)
                            if self._budget.exhausted:
                                self.ui.write_log(
                                    "SYS: Monthly API budget reached. New microphone audio is paused until the limit is changed."
                                )
                            if self._dashboard:
                                self._spawn_bg_task(self._dashboard.broadcast({
                                    "type": "budget", "estimated_usd": round(estimate, 6),
                                    "cap_usd": self._budget.cap,
                                }))

                        if sc.output_transcription and sc.output_transcription.text:
                            txt = _clean_transcript(sc.output_transcription.text)
                            if txt and txt != (out_buf[-1] if out_buf else ""):
                                out_buf.append(txt)
                                self._current_speech_text = " ".join(out_buf).strip()

                        if sc.input_transcription and sc.input_transcription.text:
                            txt = _clean_transcript(sc.input_transcription.text)
                            if txt:
                                if self._interrupted:
                                    self._interrupted = False
                                    out_buf = []
                                    self._current_speech_text = ""
                                in_buf.append(txt)
                                self._type_only_guard.observe_user_text(" ".join(in_buf))
                                self._last_user_speech = time.monotonic()

                        if sc.turn_complete:
                            if self._turn_done_event:
                                self._turn_done_event.set()

                            # If this turn_complete ends an interrupted response, clear the
                            # flag and skip all further processing for that turn.
                            if self._interrupted:
                                self._interrupted = False
                                self._current_speech_text = ""
                                in_buf  = []
                                out_buf = []
                                continue

                            full_in = " ".join(in_buf).strip()
                            if full_in:
                                self.ui.write_log(f"You: {full_in}")
                                self._session_log.append(f"User: {full_in}")
                                if self._dashboard:
                                    self._spawn_bg_task(self._dashboard.broadcast({
                                        "type": "log", "speaker": "user",
                                        "text": full_in,
                                        "ts": datetime.now().isoformat(),
                                    }))
                            in_buf = []

                            full_out = " ".join(out_buf).strip()
                            if full_out:
                                self.ui.write_log(f"{self._asst_name}: {full_out}")
                                self._session_log.append(f"{self._asst_name}: {full_out}")
                                self._last_completed_speech = full_out
                                if self._dashboard:
                                    self._spawn_bg_task(self._dashboard.broadcast({
                                        "type": "log", "speaker": "MAX",
                                        "text": full_out,
                                        "ts": datetime.now().isoformat(),
                                    }))
                            self._current_speech_text = ""
                            out_buf = []

                            # Vision injection: model finished tool-response turn → now send the image
                            if self._pending_vision and self.session:
                                import base64 as _b64
                                img_b, mime_t, question, angle = self._pending_vision
                                self._pending_vision = None
                                b64 = _b64.b64encode(img_b).decode("ascii")
                                print(f"[Vision] 📤 {len(img_b):,} bytes (angle={angle}) → main session")
                                await self.session.send_client_content(
                                    turns={"role": "user", "parts": [
                                        {"inline_data": {"mime_type": mime_t, "data": b64}},
                                        {"text": question},
                                    ]},
                                    turn_complete=True,
                                )
                                # Mark next turn_complete behaviour depending on angle
                                if self._vision_cam_active:
                                    # Camera: keep busy until MAX finishes speaking the answer
                                    self._vision_cam_active    = False
                                    self._vision_close_pending = True
                                else:
                                    # Screen-only: no camera to close; release busy flag now
                                    self._vision_busy = False
                            elif self._vision_close_pending:
                                # This turn_complete IS the vision answer — close camera + release busy flag
                                self._vision_close_pending = False
                                self._vision_busy = False
                                async def _cam_close():
                                    await asyncio.sleep(2.0)
                                    self.ui.stop_camera_stream()
                                self._spawn_bg_task(_cam_close())

                    if response.tool_call:
                        fn_responses = []
                        for fc in response.tool_call.function_calls:
                            if self._interrupted:
                                break
                            print(f"[MAX] 📞 {fc.name}")
                            tool_task = asyncio.create_task(self._execute_tool(fc))
                            self._active_tool_task = tool_task
                            try:
                                fr = await tool_task
                            except asyncio.CancelledError:
                                if not self._interrupted:
                                    raise
                                break
                            finally:
                                if self._active_tool_task is tool_task:
                                    self._active_tool_task = None
                            if self._interrupted:
                                break
                            fn_responses.append(fr)
                        if fn_responses and not self._interrupted:
                            await self.session.send_tool_response(
                                function_responses=fn_responses
                            )
        except Exception as e:
            print(f"[MAX] ❌ Recv: {e}")
            traceback.print_exc()
            raise

    async def _play_audio(self):
        print("[MAX] 🔊 Play started")

        _spk_name = get_output_device()
        _spk_dev  = audio_devices.resolve(_spk_name, "output")
        if _spk_dev is not None:
            print(f"[MAX] 🔊 Output device: {_spk_name}")

        def _open_spk(dev):
            st = sd.RawOutputStream(
                samplerate=RECEIVE_SAMPLE_RATE,
                channels=CHANNELS,
                dtype="int16",
                blocksize=CHUNK_SIZE,
                device=dev,
            )
            st.start()
            return st

        try:
            stream = _open_spk(_spk_dev)
        except Exception as _e:
            # A chosen output that the host API accepts by name but refuses to
            # open (exclusive mode, wrong sample rate, device asleep) must not
            # cost the user their voice. Fall back to the default and say so.
            if _spk_dev is None:
                raise
            print(f"[MAX] ⚠️  Output device '{_spk_name}' failed: {_e} — using default")
            self.ui.write_log(f"SYS: Speaker '{_spk_name}' unavailable — using system default.")
            stream = _open_spk(None)

        try:
            _empty_ticks = 0
            while True:
                try:
                    chunk = await asyncio.wait_for(
                        self.audio_in_queue.get(),
                        timeout=0.1
                    )
                    _empty_ticks = 0
                except asyncio.TimeoutError:
                    _empty_ticks += 1
                    # Clear speaking lock if turn is complete OR queue has stayed empty for >= 0.5s
                    if (
                        (self._turn_done_event and self._turn_done_event.is_set() and self.audio_in_queue.empty())
                        or (_empty_ticks >= 5 and self.audio_in_queue.empty())
                    ):
                        if self._is_speaking:
                            self.set_speaking(False)
                        if self._turn_done_event:
                            self._turn_done_event.clear()
                    continue

                self.set_speaking(True)

                # Batch all immediately-available chunks into one write to reduce
                # thread-pool round-trips (was one asyncio.to_thread per 50ms slice).
                # Cap at ~200 ms so interrupt() still stops audio within ~200 ms.
                batch = bytearray(chunk)
                while len(batch) < 9600:   # 9600 bytes ≈ 200 ms at 24 kHz / 16-bit mono
                    try:
                        batch.extend(self.audio_in_queue.get_nowait())
                    except asyncio.QueueEmpty:
                        break

                # Drive the HUD waveform from MAX's own voice while speaking.
                try:
                    self.ui.set_audio_level(_pcm_level(
                        np.frombuffer(bytes(batch), dtype=np.int16)))
                except Exception:
                    pass

                try:
                    await asyncio.to_thread(stream.write, bytes(batch))
                except (RuntimeError, asyncio.CancelledError):
                    break   # executor shutting down — exit cleanly
        except Exception as e:
            print(f"[MAX] ❌ Play: {e}")
            raise
        finally:
            self.set_speaking(False)
            stream.stop()
            stream.close()

    # ── Morning briefing ────────────────────────────────────────────────────────

    async def _send_startup_briefing(self) -> None:
        """
        Two-phase briefing optimized for speed:
          Phase 1 — instant greeting (no tools) → speech starts in <1s
          Phase 2 — news pre-fetched in a background thread while Phase 1 plays,
                    delivered as ready text (no Gemini tool-call round-trip) and
                    shown on the UI content panel. Waits for turn_complete event
                    instead of a fixed sleep so there is no unnecessary gap.
        """
        memory   = load_memory()
        identity = memory.get("identity", {})

        def _val(k: str) -> str:
            e = identity.get(k, {})
            return (e.get("value", "") if isinstance(e, dict) else str(e)).strip()

        lang = _val("language")
        name = _val("name")
        time_str = datetime.now().strftime("%H:%M")

        # Start fetching news immediately — runs in parallel while phase 1 plays
        loop = asyncio.get_event_loop()
        news_future = loop.run_in_executor(None, _fetch_news_sync, "top world news today")

        await asyncio.sleep(0.3)
        if not self.session:
            return

        # ── Phase 1: instant greeting ─────────────────────────────────────────
        # The briefing fires before the user has said anything, so the
        # remembered language is the only signal there is. It is a starting
        # point, not a setting: the moment they reply, their language wins.
        lang_clause = (f" Speak this greeting in {lang}, then follow the "
                       f"user's own language from their first reply onward."
                       if lang else "")
        name_clause = f" Address the user as {name}." if name else ""

        # Inject last session context if available — pop removes it so it's never repeated
        last = await asyncio.to_thread(pop_last_session)
        session_clause = ""
        if last:
            try:
                _delta = (datetime.now() - datetime.strptime(last["date"], "%Y-%m-%d")).days
                _when  = "earlier today" if _delta == 0 else ("yesterday" if _delta == 1 else f"{_delta} days ago")
            except Exception:
                _when = "last time"
            session_clause = (
                f" Also briefly and naturally mention that {_when}: {last['summary']}"
            )

        p1 = (
            f"Greet the user warmly, mention it is {time_str}, and say you are fetching today's news now.{session_clause} "
            f"Keep it to 2 short sentences max. Do not call any tools.{lang_clause}{name_clause}"
        )

        # Clear the turn-done event so we can wait for Phase 1 to finish
        if self._turn_done_event:
            self._turn_done_event.clear()

        await self.session.send_client_content(
            turns={"role": "user", "parts": [{"text": p1}]},
            turn_complete=True,
        )
        self.ui.write_log("SYS: Briefing phase 1 (greeting) sent.")

        # ── Phase 2: fire as soon as Phase 1 audio is done ───────────────────
        async def _deliver_news():
            try:
                lang_str = (f" Speak in {lang} unless the user has since "
                            f"spoken another language, in which case use theirs."
                            if lang else "")

                # Wait for news fetch (already running) and Phase 1 turn-complete
                # in parallel — whichever takes longer determines the wait time
                news_done   = news_future
                turn_waited = False
                if self._turn_done_event:
                    try:
                        await asyncio.wait_for(self._turn_done_event.wait(), timeout=6.0)
                        turn_waited = True
                    except asyncio.TimeoutError:
                        pass

                # Extra buffer: turn_complete fires when Gemini finishes *generating*
                # Phase 1, but audio may still be playing.  Waiting a beat here
                # prevents Phase 2 audio from arriving while Phase 1 is mid-sentence
                # (which sounds like a "repeated first response" to the user).
                if turn_waited:
                    await asyncio.sleep(0.8)
                else:
                    await asyncio.sleep(1.0)

                try:
                    news_text = await asyncio.wait_for(news_done, timeout=4.0)
                except Exception:
                    news_text = ""

                if not self.session:
                    return

                if news_text and len(news_text) > 60:
                    # Show on UI content panel immediately
                    self.ui.show_content("NEWS — top world news today", news_text)

                    p2 = (
                        f"[BRIEFING] Here are today's top news headlines:\n{news_text}\n\n"
                        "Pick ONE headline, summarise it in one sentence, then say the full list "
                        f"is displayed on screen. Do not call any tools.{lang_str}"
                    )
                else:
                    p2 = (
                        "News headlines could not be fetched right now. "
                        f"Let the user know briefly.{lang_str}"
                    )

                await self.session.send_client_content(
                    turns={"role": "user", "parts": [{"text": p2}]},
                    turn_complete=True,
                )
                self.ui.write_log("SYS: Briefing phase 2 (news) sent.")
            except Exception as e:
                print(f"[Briefing] Phase 2 error: {e}")
                self.ui.write_log(f"SYS: Briefing phase 2 failed: {e}")

        self._spawn_bg_task(_deliver_news())

    # ── Session memory ──────────────────────────────────────────────────────────

    async def _save_session_summary(self) -> None:
        """Summarise the current session in 1-2 sentences and save to long_term.json."""
        log = self._session_log
        if len(log) < 3:          # need at least one exchange to be worth saving
            return
        self._session_log = []    # reset immediately so the next session starts clean

        memory = load_memory()
        lang_entry = memory.get("identity", {}).get("language", {})
        lang = (lang_entry.get("value", "") if isinstance(lang_entry, dict) else str(lang_entry)).strip()
        lang = lang or "English"

        from core.memory.token_budget import TokenBudgetCompressor
        convo = TokenBudgetCompressor(max_budget=1800).compress("\n".join(log[-40:]))   # cap turns within token budget
        prompt = (
            f"Summarize this conversation in 1-2 sentences in {lang}. "
            "Focus on what the user accomplished or discussed. "
            "Output ONLY the summary text, nothing else:\n\n" + convo
        )
        try:
            from core.llm.gemini_helper import generate_content
            resp = await asyncio.to_thread(
                generate_content,
                prompt,
                api_key=_get_api_key(),
            )
            summary = (resp.text or "").strip()
            if summary:
                save_session_summary(summary, lang)
                try:
                    from core.memory.episodes import EpisodeStore
                    EpisodeStore(Path(__file__).resolve().parent / "memory" / "max_state.db").add(
                        summary, tags=["session"])
                except ValueError:
                    # Sensitive summaries are intentionally excluded from durable recall.
                    pass
        except Exception as e:
            print(f"[Memory] ⚠️ Session summary failed: {e}")

    # ── System monitor ──────────────────────────────────────────────────────────

    async def _run_system_monitor(self) -> None:
        """Background task: voice alerts when metrics exceed thresholds."""
        while True:
            await asyncio.sleep(10)
            alert = await asyncio.to_thread(self._sys_monitor.check)
            if not alert or not self.session or not self._awake:
                continue
            # Don't interrupt an active conversation
            with self._speaking_lock:
                speaking = self._is_speaking
            if speaking or (time.monotonic() - self._last_user_speech) < 10:
                continue
            try:
                await self.session.send_client_content(
                    turns={"role": "user", "parts": [{"text": alert}]},
                    turn_complete=True,
                )
            except Exception as e:
                print(f"[Monitor] ⚠️ Could not send alert: {e}")

    # ── Background monitor ──────────────────────────────────────────────────────

    async def _run_background_monitor(self) -> None:
        """Check user-configured topics once per day; speak alerts when new headlines appear."""
        await asyncio.sleep(300)          # wait 5 min after startup before first check
        while True:
            if self.session and self._awake:
                # Don't interrupt if user spoke recently or MAX is mid-sentence
                with self._speaking_lock:
                    speaking = self._is_speaking
                recent_speech = (time.monotonic() - self._last_user_speech) < 30
                if not speaking and not recent_speech:
                    try:
                        alerts = await asyncio.to_thread(monitor_check_all)
                        memory = load_memory()
                        lang_e = memory.get("identity", {}).get("language", {})
                        lang   = (lang_e.get("value", "") if isinstance(lang_e, dict) else str(lang_e)).strip() or "English"
                        for alert in alerts:
                            msg = (
                                f"{alert}\n\n"
                                f"Inform the user about this development naturally in {lang}. "
                                "One brief sentence only."
                            )
                            await self.session.send_client_content(
                                turns={"role": "user", "parts": [{"text": msg}]},
                                turn_complete=True,
                            )
                            self.ui.write_log(f"SYS: Monitor alert sent.")
                            await asyncio.sleep(6)   # gap between consecutive alerts
                    except Exception as e:
                        print(f"[Monitor] ⚠️ Background check error: {e}")
            await asyncio.sleep(1800)     # check every 30 minutes

    # ── Reminder monitor ────────────────────────────────────────────────────────

    async def _run_reminder_monitor(self) -> None:
        """Background task: continuously checks for due reminders every second.

        If a reminder hits while MAX is speaking/explaining something:
        - Drains audio playback immediately so the user hears the reminder with zero delay.
        - Delivers the reminder to the user.
        - Instructs Gemini to deliver the reminder and immediately resume telling what it
          was explaining before the interruption.
        If MAX is idle or listening, announces the reminder cleanly.
        """
        from workers.reminder_worker import ReminderWorker
        db_path = Path.home() / ".MAX" / "reminders.db"
        db_path.parent.mkdir(parents=True, exist_ok=True)
        worker = ReminderWorker(db_path)
        try:
            await asyncio.to_thread(worker.recover_inflight)
            from workers.reminder_service import ensure_pending_wakeups, refresh_wakeup
            wake_results = await asyncio.to_thread(ensure_pending_wakeups, worker)
            for reminder_id, registered, detail in wake_results:
                if not registered:
                    print(f"[Reminder] ⚠️ OS wake-up unavailable for {reminder_id}: {detail}")

            while True:
                await asyncio.sleep(1.0)
                if not self.session:
                    continue

                try:
                    due_reminders = await asyncio.to_thread(worker.claim_due)
                    if not due_reminders:
                        continue

                    # If asleep in wake-word mode, wake up to deliver the reminder
                    if self._wake_enabled and not self._awake:
                        self.wake(reason="scheduled reminder")

                    memory = load_memory()
                    lang_e = memory.get("identity", {}).get("language", {})
                    lang   = (lang_e.get("value", "") if isinstance(lang_e, dict) else str(lang_e)).strip() or "English"

                    for index, rem in enumerate(due_reminders):
                        msg = rem.text

                        # Visual HUD update
                        self.ui.show_content("REMINDER DUE", f"⏰ {msg}\n\nTime: {datetime.now().strftime('%H:%M:%S')}")
                        self.ui.write_log(f"⏰ REMINDER: {msg}")

                        with self._speaking_lock:
                            speaking = self._is_speaking

                        if speaking:
                            # MAX was actively speaking when the reminder hit!
                            interrupted_text = getattr(self, "_current_speech_text", "").strip()
                            if not interrupted_text:
                                interrupted_text = getattr(self, "_last_completed_speech", "").strip()

                            # Drain audio queue immediately so speech stops right now
                            drained = self.drain_audio()
                            print(f"[Reminder] ⏰ Interrupted speech ({drained} chunks) for reminder: '{msg}'")

                            prompt = (
                                f"[URGENT_REMINDER_INTERRUPT]\n"
                                f"A scheduled reminder has hit right now while you were speaking!\n"
                                f"Reminder: \"{msg}\"\n"
                                f"What you were saying right before this interruption: \"{interrupted_text}\"\n\n"
                                f"MANDATORY INSTRUCTIONS:\n"
                                f"1. State the reminder clearly and politely in {lang} (e.g. 'Excuse me sir, quick reminder: {msg}').\n"
                                f"2. Right after saying the reminder, smoothly resume and continue telling what you were explaining before the interruption (e.g. 'Now, continuing what I was saying: ...').\n"
                                f"Never drop or forget what you were explaining. Speak naturally in {lang}."
                            )
                        else:
                            # MAX is idle / listening
                            prompt = (
                                f"[REMINDER]\n"
                                f"A scheduled reminder has just triggered: \"{msg}\".\n"
                                f"Say this reminder clearly and politely to the user in {lang} (e.g. 'Sir, you asked me to remind you: {msg}')."
                            )

                        try:
                            await self.session.send_client_content(
                                turns={"role": "user", "parts": [{"text": prompt}]},
                                turn_complete=True,
                            )
                            await asyncio.to_thread(worker.mark_delivered, rem.id)
                            await asyncio.to_thread(refresh_wakeup, rem.id, worker)
                        except Exception as delivery_error:
                            await asyncio.to_thread(worker.delivery_failed, rem.id, str(delivery_error))
                            for unprocessed in due_reminders[index + 1:]:
                                await asyncio.to_thread(
                                    worker.delivery_failed, unprocessed.id,
                                    "Delivery batch stopped after a prior notification failed",
                                )
                            print(f"[Reminder] ⚠️ Could not deliver reminder {rem.id}: {delivery_error}")
                            break
                        await asyncio.sleep(2.0)
                except Exception as e:
                    print(f"[Reminder] ⚠️ Background check error: {e}")
        finally:
            worker.close()

    # ── Proactive mode ──────────────────────────────────────────────────────────

    async def _run_proactive_mode(self) -> None:
        """
        Background task: periodically checks if the user has been silent long enough,
        then hands time + memory context to Gemini so it can decide what (if anything)
        to say proactively. No hardcoded rules — Gemini makes the call.
        """
        while True:
            await asyncio.sleep(60)   # evaluate once per minute

            if not self.session or not self._awake:
                continue

            with self._speaking_lock:
                speaking = self._is_speaking
            if speaking:
                continue

            if not self._proactive.should_trigger(self._last_user_speech):
                continue

            self._proactive.mark_triggered()

            try:
                memory       = await asyncio.to_thread(load_memory)
                monitors     = await asyncio.to_thread(list_monitors)
                recent_turns = self._session_log[-8:] if self._session_log else []
                prompt = self._proactive.build_prompt(
                    memory       = memory,
                    monitors     = monitors or None,
                    recent_turns = recent_turns or None,
                )
                await self.session.send_client_content(
                    turns={"role": "user", "parts": [{"text": prompt}]},
                    turn_complete=True,
                )
                self.ui.write_log("SYS: Proactive check-in.")
            except Exception as e:
                print(f"[Proactive] ⚠️ {e}")

    # ── Phone audio relay ────────────────────────────────────────────────────────

    async def _relay_phone_audio(self) -> None:
        """Forward phone mic PCM chunks from dashboard queue into the Gemini Live session."""
        q = self._dashboard._phone_audio_queue
        while True:
            try:
                chunk = await asyncio.wait_for(q.get(), timeout=1.0)
            except asyncio.TimeoutError:
                # No audio for 1 s → phone mic inactive, give PC mic back
                self._phone_active = False
                continue
            self._phone_active = True   # phone is streaming — silence PC mic
            with self._speaking_lock:
                speaking = self._is_speaking
            if not speaking and not self.ui.muted:
                try:
                    self.out_queue.put_nowait(chunk)
                except asyncio.QueueFull:
                    pass

    def _on_phone_connected(self) -> None:
        self.ui.write_log("SYS: Phone connected via Remote Dashboard.")
        self.ui.notify_phone_connected()

    # ── dashboard command relay ─────────────────────────────────────────────

    async def _process_dashboard_commands(self) -> None:
        while True:
            try:
                text = await asyncio.wait_for(
                    self._dashboard._command_queue.get(), timeout=0.5
                )
                if not text:
                    continue
                # Wait up to 8s for session to become ready after a wake
                for _ in range(80):
                    if self.session:
                        break
                    await asyncio.sleep(0.1)
                if self.session:
                    # A remote command is deliberate control and the phone user
                    # has no desktop WAKE button — so it wakes MAX if asleep.
                    if self._wake_enabled and not self._awake:
                        self.wake(reason="remote command")
                    await self.session.send_client_content(
                        turns={"role": "user", "parts": [{"text": text}]},
                        turn_complete=True,
                    )
                    self.ui.write_log(f"[Web]: {text}")
                else:
                    print(f"[Dashboard] Dropped command (no session): {text}")
            except asyncio.TimeoutError:
                pass
            except Exception as e:
                print(f"[Dashboard] Command error: {e}")
                await asyncio.sleep(0.5)

    # ── main loop ───────────────────────────────────────────────────────────

    async def run(self):
        self._loop = asyncio.get_event_loop()
        self._reconnect_event = asyncio.Event()

        # ── Wire the shared core services to the interface ───────────────────
        # The confirmation gate is useless without a way to ask, and a memory
        # trim is invisible without a way to say so. Both are bound once here
        # rather than passed down through every action signature.
        confirm_gate.bind(
            show = self.ui.show_confirm,
            hide = self.ui.hide_confirm,
            log  = self.ui.write_log,
        )
        set_trim_notifier(self.ui.write_log)

        # Tell the device picker the exact rates the streams open at, from the
        # constants that actually open them — so it can never list a device that
        # cannot be opened at them.
        audio_devices.configure(SEND_SAMPLE_RATE, RECEIVE_SAMPLE_RATE)

        # Enumerate audio devices off-thread. The settings drawer must never pay
        # for host-API enumeration on the Qt thread.
        audio_devices.prefetch()

        # Start dashboard (optional — needs: pip install fastapi "uvicorn[standard]" cryptography)
        try:
            from dashboard.server import DashboardServer
            self._dashboard = DashboardServer()
            self._dashboard.set_connect_callback(self._on_phone_connected)
            self._spawn_bg_task(self._dashboard.serve())
            # Runs for the whole lifetime, not just inside an active session
            self._spawn_bg_task(self._process_dashboard_commands())
        except Exception as e:
            print(f"[Dashboard] Disabled: {e}")
            self._dashboard = None

        network_error = False
        while True:
            try:
                print("[MAX] Connecting...")
                self.ui.set_state("THINKING")
                _resumed_with = self._resume_handle is not None
                config = self._build_config()

                # Fresh client on every reconnect — avoids stale HTTP session state
                # v1alpha carries proactive audio; if it gets rejected we fall
                # back to v1beta.
                client = genai.Client(
                    api_key=_get_api_key(),
                    http_options={"api_version": "v1alpha" if self._enhanced_live else "v1beta"}
                )

                async with (
                    client.aio.live.connect(model=LIVE_MODEL, config=config) as session,
                    asyncio.TaskGroup() as tg,
                ):
                    self.session          = session
                    self.audio_in_queue   = asyncio.Queue()
                    self.out_queue        = asyncio.Queue(maxsize=200)
                    self._turn_done_event = asyncio.Event()

                    # Send any text commands queued before connection was ready
                    while self._pending_text_commands:
                        q_text = self._pending_text_commands.pop(0)
                        self._type_only_guard.observe_user_text(q_text)
                        print(f"[MAX] 📤 Sending queued text command: {q_text}")
                        tg.create_task(
                            self.session.send_client_content(
                                turns={"role": "user", "parts": [{"text": q_text}]},
                                turn_complete=True,
                            )
                        )

                    # Reset transient state that must not carry over from a previous session
                    self._pending_vision       = None
                    self._vision_cam_active    = False
                    self._vision_close_pending = False
                    self._vision_busy          = False
                    self._vision_last_time     = 0.0
                    self._interrupted          = False

                    print("[MAX] Connected.")
                    network_error = False
                    if _resumed_with:
                        # Say it plainly: the difference between "it reconnected"
                        # and "it reconnected and still knows what we were doing"
                        # is the whole point, and it is invisible otherwise.
                        self.ui.write_log("SYS: Reconnected — conversation restored.")

                    # Wake word: if enabled, come up ASLEEP (mic gated, silent)
                    # until the user says "Hey MAX" or taps wake in the UI.
                    if self._wake_enabled:
                        self._ensure_wake_detector()
                        self._awake = False
                        self.ui.set_state("SLEEPING")
                        self.ui.write_log("SYS: MAX online — sleeping. Say 'Hey MAX' to wake me.")
                    else:
                        self._awake = True
                        self.ui.set_state("LISTENING")
                        self.ui.write_log("SYS: MAX online.")

                    if self._dashboard:
                        await self._dashboard.broadcast({"type": "status", "state": "active"})

                    self._reconnect_event.clear()  # ignore requests from before this session
                    tg.create_task(self._watch_reconnect())
                    tg.create_task(self._send_realtime())
                    tg.create_task(self._listen_audio())
                    tg.create_task(self._receive_audio())
                    tg.create_task(self._play_audio())
                    tg.create_task(self._run_system_monitor())
                    tg.create_task(self._run_background_monitor())
                    tg.create_task(self._run_proactive_mode())
                    tg.create_task(self._run_reminder_monitor())
                    tg.create_task(self._run_sleep_watch())
                    if self._dashboard:
                        tg.create_task(self._relay_phone_audio())

                    # Morning briefing — fires once per process launch (if enabled).
                    # Skipped in wake-word mode: it comes up asleep, and a briefing
                    # would mean talking while "asleep".
                    if not self._briefing_sent and get_brief_enabled() and self._awake:
                        self._briefing_sent = True
                        tg.create_task(self._send_startup_briefing())

            except KeyboardInterrupt:
                raise
            except SystemExit:
                raise
            except BaseException as e:
                # Catches both Exception and BaseExceptionGroup (Python 3.11+
                # TaskGroup raises BaseExceptionGroup when tasks are cancelled
                # externally, which `except Exception` would miss, letting the
                # exception escape the while-loop and causing asyncio.run() to
                # start shutdown — resulting in "executor after shutdown" errors).
                # Voluntary reconnect (voice change) — not an error. Rebuild the
                # session immediately with no backoff and no scary logs.
                if _is_reconnect_signal(e):
                    print("[MAX] Voluntary reconnect requested.")
                    if not _keep_context_of(e):
                        # A deliberate clean slate (voice change) — drop the
                        # handle so the next connect really does start empty.
                        self._resume_handle = None
                    self._conn_backoff = 0
                    continue

                # A resumption handle the server will not accept — expired, or
                # belonging to a session it has since dropped. Without this, the
                # same dead handle would be replayed on every retry and the
                # assistant would never come back at all: the feature meant to
                # survive a reconnect would be the thing preventing one. Drop it
                # once and let the next attempt start clean.
                if _resumed_with and (
                    "resum" in str(e).lower()
                    or "handle" in str(e).lower()
                    or "INVALID_ARGUMENT" in str(e)
                    or "NOT_FOUND" in str(e)
                ):
                    print("[MAX] 🔗 Resumption handle rejected — starting a fresh session")
                    self.ui.write_log("SYS: Could not restore the conversation — starting fresh.")
                    self._resume_handle = None
                    self._conn_backoff = 0
                    continue

                err_str = str(e)
                print(f"[MAX] Error ({type(e).__name__}): {e}")
                traceback.print_exc()

                # Proactive audio rejected by the server (preview API drift) —
                # drop it and reconnect with the plain config.
                if self._enhanced_live and (
                    "INVALID_ARGUMENT" in err_str
                    or "proactiv" in err_str.lower()
                    or "Unknown name" in err_str
                    or "unexpected keyword" in err_str
                ):
                    self._enhanced_live = False
                    self.ui.write_log(
                        "SYS: Proactive audio unavailable — reconnecting without it."
                    )
                    continue

                # Invalid API key — stop hammering the API, prompt re-configuration
                if (
                    "API key not valid" in err_str
                    or "API_KEY_INVALID" in err_str
                    or "Gemini API key is missing" in err_str
                    or "Gemini API configuration is missing or invalid" in err_str
                ):
                    self.ui.write_log("ERR: Gemini API key is missing or invalid — please re-enter your key.")
                    self.ui.set_state("SLEEPING")
                    self.ui.prompt_reconfig()
                    while not self.ui._win._ready:
                        await asyncio.sleep(1)
                    print("[MAX] New API key saved — reconnecting...")
                    self._conn_backoff = 3
                    continue

                # Network / timeout errors — log clearly and back off
                is_net_err = any(k in err_str for k in (
                    "TimeoutError", "timed out", "getaddrinfo", "CancelledError",
                    "ConnectionRefusedError", "OSError", "Cannot connect",
                ))
                if is_net_err:
                    network_error = True
                    _conn_backoff = min(getattr(self, "_conn_backoff", 3) * 2, 60)
                    self._conn_backoff = _conn_backoff
                    if "getaddrinfo" in err_str.lower() or "11001" in err_str:
                        self.ui.write_log(
                            "NET: DNS cannot resolve generativelanguage.googleapis.com. "
                            f"Check internet/DNS access; retrying in {_conn_backoff}s."
                        )
                    else:
                        self.ui.write_log(
                            f"NET: Gemini connection failed — retrying in {_conn_backoff}s."
                        )
                else:
                    self._conn_backoff = 3
            finally:
                self.session = None
                # Only save if there was a real conversation (≥3 turns)
                if len(self._session_log) >= 3:
                    self._spawn_bg_task(self._save_session_summary())

            self.set_speaking(False)
            self.ui.set_state("ERROR" if network_error else "SLEEPING")

            if self._dashboard:
                await self._dashboard.broadcast({"type": "status", "state": "sleeping"})

            delay = getattr(self, "_conn_backoff", 3)
            print(f"[MAX] Reconnecting in {delay}s...")
            await asyncio.sleep(delay)

def main():
    ui = MAXUI("face.png")
    live_holder: list[MaxLive] = []

    def runner():
        ui.wait_for_api_key()
        MAX = MaxLive(ui)
        live_holder.append(MAX)
        try:
            asyncio.run(MAX.run())
        except KeyboardInterrupt:
            print("\n🔴 Shutting down...")
        finally:
            MAX.shutdown_cleanup()

    def on_quit():
        for instance in live_holder:
            instance.shutdown_cleanup()

    ui._app.aboutToQuit.connect(on_quit)
    threading.Thread(target=runner, daemon=True).start()
    ui.root.mainloop()

if __name__ == "__main__":
    main()


