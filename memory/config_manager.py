import json
import os
import sys
import base64
import ctypes
from ctypes import wintypes
from pathlib import Path

def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

BASE_DIR    = get_base_dir()
CONFIG_DIR  = BASE_DIR / "config"
CONFIG_FILE = CONFIG_DIR / "api_keys.json"

def ensure_config_dir() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)

def config_exists() -> bool:
    return CONFIG_FILE.exists()


def _load_raw_config() -> dict:
    if not CONFIG_FILE.exists():
        return {}
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _dpapi_protect(value: str) -> str:
    """Encrypt a secret for the current Windows user with the OS DPAPI."""
    if os.name != "nt":
        raise RuntimeError("Windows DPAPI is unavailable on this operating system.")

    class _DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

    raw = value.encode("utf-8")
    source_buf = ctypes.create_string_buffer(raw)
    source = _DataBlob(len(raw), ctypes.cast(source_buf, ctypes.POINTER(ctypes.c_byte)))
    output = _DataBlob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DataBlob), wintypes.LPCWSTR, ctypes.POINTER(_DataBlob),
        wintypes.LPVOID, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.LocalFree.restype = wintypes.HLOCAL
    if not crypt32.CryptProtectData(
        ctypes.byref(source), "MAX Gemini API key", None, None, None, 0,
        ctypes.byref(output),
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        encrypted = ctypes.string_at(output.pbData, output.cbData)
        return base64.b64encode(encrypted).decode("ascii")
    finally:
        kernel32.LocalFree(output.pbData)


def _dpapi_unprotect(value: str) -> str:
    """Decrypt a current-user DPAPI secret written by :func:`_dpapi_protect`."""
    if os.name != "nt":
        raise RuntimeError("Windows DPAPI is unavailable on this operating system.")

    class _DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

    raw = base64.b64decode(value, validate=True)
    source_buf = ctypes.create_string_buffer(raw)
    source = _DataBlob(len(raw), ctypes.cast(source_buf, ctypes.POINTER(ctypes.c_byte)))
    output = _DataBlob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DataBlob), ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(_DataBlob), wintypes.LPVOID, wintypes.LPVOID,
        wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.LocalFree.restype = wintypes.HLOCAL
    if not crypt32.CryptUnprotectData(
        ctypes.byref(source), None, None, None, None, 0, ctypes.byref(output),
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(output.pbData, output.cbData).decode("utf-8")
    finally:
        kernel32.LocalFree(output.pbData)

def save_api_keys(gemini_api_key: str, os_system: str | None = None) -> None:
    """Persist the key in the OS credential store or as a DPAPI blob on Windows."""
    ensure_config_dir()
    key = gemini_api_key.strip()
    if not key:
        raise ValueError("Enter a Gemini API key before initialising MAX.")
    key_saved = False
    if key:
        from core.max_infra.vault import Vault, HAS_KEYRING, keyring
        if HAS_KEYRING and keyring is not None:
            try:
                keyring.set_password("max_vault_gemini", "api_key", key)
                if keyring.get_password("max_vault_gemini", "api_key") != key:
                    raise RuntimeError("The OS credential store did not verify the saved key.")
                Vault.get_instance().set_secret("gemini", "api_key", key)
                key_saved = True
            except Exception:
                # Some systems have the package but no usable keyring backend.
                key_saved = False

    if not key_saved:
        if os.name != "nt":
            raise RuntimeError(
                "Secure key storage is unavailable. Install and configure keyring, then retry."
            )
        try:
            encrypted_key = _dpapi_protect(key)
            if _dpapi_unprotect(encrypted_key) != key:
                raise RuntimeError("Windows could not verify the encrypted API key.")
        except Exception as exc:
            raise RuntimeError(f"Could not securely save the API key: {exc}") from exc

    data = _load_raw_config()

    # Remove legacy plaintext or stale fallback values after secure storage verifies.
    data.pop("gemini_api_key", None)
    data.pop("gemini_api_key_dpapi", None)
    if not key_saved:
        data["gemini_api_key_dpapi"] = encrypted_key
    if os_system:
        data["os_system"] = os_system

    CONFIG_FILE.write_text(
        json.dumps(data, indent=2),
        encoding="utf-8"
    )

def load_api_keys() -> dict:
    """Load non-secret settings; secret values are available only via get_* calls."""
    data = _load_raw_config()
    data.pop("gemini_api_key", None)
    return data

def get_gemini_key() -> str | None:
    from core.max_infra.vault import Vault, HAS_KEYRING
    vault = Vault.get_instance()
    secret = vault.get_secret("gemini", "api_key")
    if secret:
        return secret

    # Support normal environment based deployments as well as Vault's namespaced
    # MAX_VAULT_* convention. This also lets packaged launches use .env loaders
    # without forcing the setup dialog to appear.
    value = os.environ.get("GEMINI_API_KEY", "").strip()
    if value:
        return value

    encrypted = _load_raw_config().get("gemini_api_key_dpapi")
    if isinstance(encrypted, str) and encrypted:
        try:
            return _dpapi_unprotect(encrypted)
        except Exception:
            pass

    legacy = _load_raw_config().get("gemini_api_key")
    # Import an old config key only when it can be removed from disk safely.
    if legacy and (HAS_KEYRING or os.name == "nt"):
        try:
            save_api_keys(legacy)
            return legacy
        except Exception:
            pass
    return None

def is_configured() -> bool:
    key = get_gemini_key()
    return bool(key and len(key) > 15)


def get_assistant_name() -> str:
    """Return the configured assistant name, or 'MAX' if not set."""
    return load_api_keys().get("assistant_name", "MAX") or "MAX"


def get_user_name() -> str:
    """Return the configured user name for addressing."""
    return load_api_keys().get("user_name", "")


def save_assistant_config(assistant_name: str, user_name: str) -> None:
    """Persist assistant name and user name to config."""
    ensure_config_dir()
    data = _load_raw_config()
    data.pop("gemini_api_key", None)
    data["assistant_name"] = assistant_name.strip() or "MAX"
    data["user_name"] = user_name.strip()
    CONFIG_FILE.write_text(json.dumps(data, indent=4), encoding="utf-8")


# ── Assistant voice ──────────────────────────────────────────────────────────
# Gemini Live prebuilt voices. Names are proper nouns — identical in every
# language, so this list is safe to show verbatim in any locale.
AVAILABLE_VOICES = ["Charon", "Puck", "Kore", "Fenrir", "Aoede"]
DEFAULT_VOICE    = "Charon"


def get_voice() -> str:
    """Return the configured Live voice, falling back to the default if unset
    or if the stored value is not a voice we recognise."""
    v = load_api_keys().get("voice_name", DEFAULT_VOICE) or DEFAULT_VOICE
    return v if v in AVAILABLE_VOICES else DEFAULT_VOICE


def save_voice(voice_name: str) -> None:
    """Persist the chosen Live voice. Unknown names collapse to the default so a
    bad value can never reach the API and break the session."""
    v = (voice_name or "").strip()
    _patch_config(voice_name=v if v in AVAILABLE_VOICES else DEFAULT_VOICE)


def get_wake_word_enabled() -> bool:
    """Whether local wake-word gating is on (assistant sleeps until 'Hey MAX')."""
    return load_api_keys().get("wake_word_enabled", False)


def save_wake_word_enabled(enabled: bool) -> None:
    _patch_config(wake_word_enabled=bool(enabled))


def get_brief_enabled() -> bool:
    return load_api_keys().get("morning_brief_enabled", True)


def save_brief_enabled(enabled: bool) -> None:
    _patch_config(morning_brief_enabled=bool(enabled))


# ── Audio devices ────────────────────────────────────────────────────────────
# Stored as device NAMES, not sounddevice indices. Indices shift every time a
# USB device is plugged in or removed, so a saved index silently starts pointing
# at a different microphone. The empty string means "system default", which is
# both the factory setting and what an unresolvable saved device falls back to —
# so unplugging a headset degrades to the built-in speakers instead of crashing.

def _patch_config(**fields) -> None:
    """Read-modify-write one or more keys in api_keys.json.

    Every setter in this file open-coded this. Collapsing it here means a new
    setting is one line, and there is one place where a corrupt config file is
    handled instead of nine."""
    ensure_config_dir()
    data = _load_raw_config()
    data.pop("gemini_api_key", None)
    data.update(fields)
    CONFIG_FILE.write_text(json.dumps(data, indent=4), encoding="utf-8")


def get_input_device() -> str:
    """Microphone device name, or '' for the system default."""
    return (load_api_keys().get("input_device", "") or "").strip()


def save_input_device(name: str) -> None:
    _patch_config(input_device=(name or "").strip())


def get_output_device() -> str:
    """Speaker device name, or '' for the system default."""
    return (load_api_keys().get("output_device", "") or "").strip()


def save_output_device(name: str) -> None:
    _patch_config(output_device=(name or "").strip())


def get_plugin_enabled(plugin_name: str) -> bool:
    """Plugins are enabled by default the moment they're discovered (opt-out model)."""
    return load_api_keys().get("plugins_enabled", {}).get(plugin_name, True)


# ── Per-plugin settings ("tokens" / connection details) ───────────────────────
# Generic store so a plugin can declare its own config fields (PLUGIN_SETTINGS)
# and the settings UI renders + persists them WITHOUT any core edit — keeping the
# drop-in model intact. Values live under plugin_config[<namespace>][<key>].
# A namespace defaults to the plugin name, but a suite of plugins (e.g. the
# printer control/watchdog/autoeject trio) can share ONE namespace.
def get_plugin_config(namespace: str) -> dict:
    """All stored values for a namespace (empty dict if none set yet)."""
    cfg = load_api_keys().get("plugin_config")
    val = cfg.get(namespace) if isinstance(cfg, dict) else None
    return dict(val) if isinstance(val, dict) else {}


def get_plugin_setting(namespace: str, key: str, default=None):
    """A single value from a namespace, or `default` if unset."""
    return get_plugin_config(namespace).get(key, default)


def save_plugin_config(namespace: str, values: dict) -> None:
    """Merge `values` into a namespace's stored config (read-modify-write, like
    every other helper here). Only the provided keys are touched."""
    ensure_config_dir()
    data = _load_raw_config()
    data.pop("gemini_api_key", None)
    pc = data.get("plugin_config")
    if not isinstance(pc, dict):
        pc = {}
    cur = pc.get(namespace)
    if not isinstance(cur, dict):
        cur = {}
    cur.update(values)
    pc[namespace] = cur
    data["plugin_config"] = pc
    CONFIG_FILE.write_text(json.dumps(data, indent=4), encoding="utf-8")


def save_plugin_enabled(plugin_name: str, enabled: bool) -> None:
    ensure_config_dir()
    data = _load_raw_config()
    data.pop("gemini_api_key", None)
    plugins_cfg = data.get("plugins_enabled")
    if not isinstance(plugins_cfg, dict):
        plugins_cfg = {}
    plugins_cfg[plugin_name] = enabled
    data["plugins_enabled"] = plugins_cfg
    CONFIG_FILE.write_text(json.dumps(data, indent=4), encoding="utf-8")
