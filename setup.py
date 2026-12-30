"""CyberBlack AI-agent MAX + MAX OS + LAYA — Automated Setup and Package Installer.

Dual-Mode Architecture:
1. Environment Setup Runner (Default CLI):
   Executes one-command setup: validates Python 3.11+, creates `.venv` if not
   already active, upgrades pip, installs all dependencies from
   requirements.txt, provisions Playwright browser engines (chromium + firefox),
   ensures necessary runtime directories/templates, and verifies imports.
   Usage: python setup.py

2. Standard Setuptools Build/Install:
   Supports standard Python packaging commands (pip install -e ., python -m build, etc.).
   Usage: pip install -e .
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

# Ensure UTF-8 output on Windows consoles to prevent charmap encoding errors
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

OS = platform.system()  # "Windows" | "Darwin" | "Linux"
ROOT_DIR = Path(__file__).resolve().parent
MIN_PYTHON = (3, 11)

INSTALL_REQUIRES = [
    # Core: UI, Audio, Gemini Live
    "PyQt6>=6.5.0",
    "sounddevice>=0.4.6",
    "numpy>=1.24.0",
    "google-genai>=2.8.0",
    # Web Search & Browser Automation
    "requests>=2.31.0",
    "beautifulsoup4>=4.12.0",
    "ddgs>=7.0.0",
    "playwright>=1.40.0",
    # Automation & Perception / Input Control
    "pyautogui>=0.9.54",
    "pyperclip>=1.8.2",
    "pygetwindow>=0.0.9",
    # Vision & Multimedia
    "pillow>=10.0.0",
    "opencv-python>=4.8.0",
    "mss>=9.0.0",
    # System, Files & Documents
    "psutil>=5.9.0",
    "send2trash>=1.8.0",
    "youtube-transcript-api>=0.6.1",
    "python-pptx>=0.6.21",
    "openpyxl>=3.1.0",
    # Remote Dashboard & Network APIs
    "fastapi>=0.110.0",
    "uvicorn[standard]>=0.27.0",
    "cryptography>=42.0.0",
    "python-multipart>=0.0.9",
    "qrcode[pil]>=7.4.2",
    "httpx>=0.27.0",
    "pydantic>=2.0.0",
    "pydantic-settings>=2.0.0",
    "pyyaml>=6.0",
    "jsonschema>=4.20.0",
    "keyring>=25.0.0",
    # Plugin Extras: Gmail / Google Calendar / Smart Lighting
    "google-api-python-client>=2.100.0",
    "google-auth-oauthlib>=1.1.0",
    "tinytuya>=1.13.0",
    # Timezone & Windows-Only Native Bindings
    "tzlocal>=5.2",
    'comtypes>=1.2.0; sys_platform == "win32"',
    'pycaw>=20230407; sys_platform == "win32"',
    'win10toast>=0.9; sys_platform == "win32"',
    'pywinauto>=0.6.8; sys_platform == "win32"',
    'pywin32>=306; sys_platform == "win32"',
    'wmi>=1.5.1; sys_platform == "win32"',
]

EXTRAS_REQUIRE = {
    "test": [
        "pytest>=7.4.0",
        "pytest-asyncio>=0.21.0",
        "pytest-cov>=4.1.0",
        "hypothesis>=6.90.0",
    ],
    "wake_word": [
        "openwakeword>=0.6.0",
    ],
}


def _run(label: str, args: list[str]) -> None:
    print(f"\n▶ {label}")
    try:
        subprocess.run(args, check=True)
    except subprocess.CalledProcessError as exc:
        print(f"❌ Command failed with exit code {exc.returncode}: {' '.join(args)}")
        raise


def ensure_runtime_directories() -> None:
    """Creates essential runtime directories and template files if missing."""
    dirs = [
        ROOT_DIR / "config",
        ROOT_DIR / "memory",
        ROOT_DIR / "memory" / "backups",
        ROOT_DIR / "logs",
        ROOT_DIR / "notes",
        ROOT_DIR / ".snapshots",
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)

    # Initialize .gitkeep files for clean state
    for keep_dir in (ROOT_DIR / "logs", ROOT_DIR / "notes", ROOT_DIR / "memory" / "backups"):
        keep_file = keep_dir / ".gitkeep"
        if not keep_file.exists():
            keep_file.write_text("", encoding="utf-8")

    # Initialize configuration templates if not present
    api_keys_file = ROOT_DIR / "config" / "api_keys.json"
    api_keys_example = ROOT_DIR / "config" / "api_keys.example.json"
    if not api_keys_file.exists() and api_keys_example.exists():
        shutil.copyfile(api_keys_example, api_keys_file)
        print("📋 Initialized config/api_keys.json from clean template.")

    env_file = ROOT_DIR / ".env"
    env_example = ROOT_DIR / ".env.example"
    if not env_file.exists() and env_example.exists():
        shutil.copyfile(env_example, env_file)
        print("📋 Initialized .env from clean template.")

    print("📁 Runtime directories verified (config, memory, logs, notes, .snapshots).")


def ensure_python_version() -> None:
    """Ensure the active Python interpreter meets the minimum version."""
    if sys.version_info < MIN_PYTHON:
        detected = ".".join(str(part) for part in sys.version_info[:3])
        hint = "py -3.11 setup.py" if OS == "Windows" else "python3.11 setup.py"
        print(f"❌ Python 3.11 or newer is required (detected {detected}).")
        print(f"👉 Retry with Python 3.11+: {hint}")
        sys.exit(1)


def _is_active_virtualenv() -> bool:
    """Return True when running inside an already-activated virtual environment."""
    return sys.prefix != getattr(sys, "base_prefix", sys.prefix) or bool(os.environ.get("VIRTUAL_ENV"))


def _venv_python_path(venv_dir: Path) -> Path:
    """Return the expected Python executable path inside *venv_dir*."""
    if OS == "Windows":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def ensure_virtualenv() -> Path:
    """Reuse an active virtual environment or create/validate `.venv`."""
    if _is_active_virtualenv():
        target = Path(sys.executable)
        print(f"🐍 Using active virtual environment: {target}")
        return target

    venv_dir = ROOT_DIR / ".venv"
    venv_python = _venv_python_path(venv_dir)

    if not venv_python.exists():
        try:
            _run(f"Creating virtual environment at {venv_dir}...", [sys.executable, "-m", "venv", str(venv_dir)])
        except subprocess.CalledProcessError:
            if OS == "Linux":
                print("ℹ️  On Debian/Ubuntu, you may need: sudo apt install python3-venv")
            raise
    else:
        print(f"🐍 Using existing virtual environment: {venv_python}")

    if not venv_python.exists():
        raise RuntimeError(f"Virtual environment created without Python executable at {venv_python}")

    ver_check = subprocess.run(
        [str(venv_python), "-c", "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"],
        capture_output=True,
    )
    if ver_check.returncode != 0:
        raise RuntimeError(
            f"Existing virtual environment at {venv_dir} uses Python older than 3.11. "
            "Remove .venv and re-run setup.py with Python 3.11+."
        )

    pip_check = subprocess.run([str(venv_python), "-m", "pip", "--version"], capture_output=True)
    if pip_check.returncode != 0:
        _run("Bootstrapping pip inside .venv...", [str(venv_python), "-m", "ensurepip", "--upgrade"])

    return venv_python


def install_dependencies(target_python: Path) -> None:
    """Upgrade pip and install project dependencies inside *target_python*."""
    print("\n▶ Upgrading pip inside virtual environment...")
    pip_upgrade = subprocess.run([str(target_python), "-m", "pip", "install", "--upgrade", "pip"])
    if pip_upgrade.returncode != 0:
        print("⚠️  Could not upgrade pip (continuing with existing pip version).")

    req_file = ROOT_DIR / "requirements.txt"
    if req_file.exists():
        _run(
            "Installing Python dependencies from requirements.txt...",
            [str(target_python), "-m", "pip", "install", "-r", str(req_file)],
        )
    else:
        print("⚠️  requirements.txt not found. Falling back to setup.py dependency list.")
        _run(
            "Installing Python dependencies from setup.py requirements...",
            [str(target_python), "-m", "pip", "install", *INSTALL_REQUIRES, *EXTRAS_REQUIRE["test"]],
        )


def install_playwright_browsers(target_python: Path) -> bool:
    """Install Chromium and Firefox Playwright browsers inside *target_python*."""
    try:
        _run(
            "Installing Playwright browser engines (chromium + firefox)...",
            [str(target_python), "-m", "playwright", "install", "chromium", "firefox"],
        )
        return True
    except Exception as exc:
        print(f"⚠️  Playwright browser installation warning: {exc}")
        print(f'   Retry manually via: "{target_python}" -m playwright install chromium firefox')
        return False


def verify_environment(target_python: Path) -> bool:
    """Run OS-specific checks and verify core imports inside *target_python*."""
    all_ok = True

    if OS == "Windows":
        win32_check = subprocess.run(
            [str(target_python), "-c", "import win32com.client"],
            capture_output=True,
            text=True,
        )
        if win32_check.returncode == 0:
            print("✅ pywin32 COM client verified inside virtual environment.")
        else:
            postinstall_candidates = [
                target_python.parent / "pywin32_postinstall.py",
                target_python.parent / "Scripts" / "pywin32_postinstall.py",
            ]
            postinstall = next((p for p in postinstall_candidates if p.exists()), postinstall_candidates[0])
            if postinstall.exists():
                repair = subprocess.run([str(target_python), str(postinstall), "-install"])
                recheck = subprocess.run(
                    [str(target_python), "-c", "import win32com.client"],
                    capture_output=True,
                )
                if repair.returncode == 0 and recheck.returncode == 0:
                    print("✅ pywin32 COM client registered via postinstall.")
                else:
                    all_ok = False
                    print(
                        "\n⚠️  pywin32 did not register cleanly. If desktop automation fails, run:\n"
                        f'    "{target_python}" -m pip install --force-reinstall pywin32\n'
                        f'    "{target_python}" "{postinstall}" -install'
                    )
            else:
                all_ok = False
                print(
                    "\n⚠️  pywin32 COM client check failed. If desktop automation fails, run:\n"
                    f'    "{target_python}" -m pip install --force-reinstall pywin32'
                )
    elif OS == "Linux":
        print(
            "\nℹ️  Linux note — OS actions shell out to native tools:\n"
            "    • volume      → pulseaudio-utils (pactl)\n"
            "    • brightness  → brightnessctl\n"
            "    • reminders   → systemd (systemd-run) or 'at'\n"
            "    • open URLs   → xdg-utils (xdg-open)"
        )
    elif OS == "Darwin":
        print(
            "\nℹ️  macOS note — volume, brightness, and reminders use native osascript/LaunchAgents.\n"
            f'    For Safari browser automation: "{target_python}" -m playwright install webkit'
        )

    core_check = subprocess.run(
        [str(target_python), "-c", "import PyQt6, sounddevice, numpy, google.genai, playwright"],
        capture_output=True,
        text=True,
    )
    if core_check.returncode == 0:
        print("✅ Core runtime packages verified (PyQt6, sounddevice, numpy, google-genai, playwright).")
    else:
        all_ok = False
        err = (core_check.stderr or core_check.stdout).strip()
        print(f"⚠️  Core runtime import check reported an issue:\n    {err}")

    return all_ok


def main_installer() -> None:
    """One-command environment setup for CyberBlack AI-agent MAX."""
    ensure_python_version()

    print("=" * 70)
    print(f"⚙️  CyberBlack AI-agent MAX + MAX OS + LAYA: Setup — Detected OS: {OS or 'unknown'}")
    print(f"   Python Version: {sys.version.split()[0]} ({sys.executable})")
    print("=" * 70)

    # 1. Directory Structure & Templates
    ensure_runtime_directories()

    # 2. Virtual Environment (.venv)
    target_python = ensure_virtualenv()

    # 3. Python Dependencies
    install_dependencies(target_python)

    # 4. Playwright Browser Engines
    playwright_ok = install_playwright_browsers(target_python)

    # 5. OS-Specific Configuration & Import Verification
    verify_ok = verify_environment(target_python)

    if OS == "Windows":
        activate_hint = r".\.venv\Scripts\Activate.ps1"
    else:
        activate_hint = "source .venv/bin/activate"

    status_line = (
        "✅ Setup complete! Next steps:"
        if (playwright_ok and verify_ok)
        else "⚠️  Setup finished with warnings (see above). Next steps:"
    )

    print("\n" + "=" * 70)
    print(status_line)
    print("   1) Run MAX Desktop / Voice HUD: python main.py")
    print(f"   2) Activate .venv for CLI/tests: {activate_hint}")
    print("   3) Run CLI Chat (inside .venv): python friday_cli.py")
    print("   4) Verify Test Suite (.venv):   python -m pytest -q")
    print("   5) Add your Gemini API key in config/api_keys.json or when prompted on launch.")
    print("=" * 70 + "\n")


def _run_setuptools() -> None:
    """Standard setuptools packaging execution."""
    try:
        from setuptools import find_packages, setup
    except ImportError:
        print("❌ setuptools is required for build/install operations. Run: pip install setuptools")
        sys.exit(1)

    setup(
        name="cyberblack-ai-agent-max",
        version="3.1.0",
        description="CyberBlack MAX voice-enabled desktop assistant",
        long_description=(
            (ROOT_DIR / "README.md").read_text(encoding="utf-8")
            if (ROOT_DIR / "README.md").exists()
            else (ROOT_DIR / "readme.md").read_text(encoding="utf-8")
            if (ROOT_DIR / "readme.md").exists()
            else ""
        ),
        long_description_content_type="text/markdown",
        author="CyberBlack & MAX Autonomous Systems",
        packages=find_packages(
            include=[
                "core*",
                "actions*",
                "dashboard*",
                "ui*",
                "memory*",
                "workers*",
                "tools*",
                "skills*",
            ]
        ),
        py_modules=["main", "friday_cli", "ui"],
        python_requires=">=3.11",
        data_files=[(".", ["THIRD_PARTY_NOTICES.md"])],
        entry_points={
            "console_scripts": [
                "cyberblack-max=main:main",
                "friday=friday_cli:main",
                "max-cli=friday_cli:main",
            ],
        },
        install_requires=INSTALL_REQUIRES,
        extras_require=EXTRAS_REQUIRE,
    )


def is_build_tool() -> bool:
    """Returns True if executed inside pip/setuptools/build isolation."""
    build_indicators = ("setuptools.build_meta", "pip", "build", "wheel")
    return any(ind in sys.modules for ind in build_indicators)


if __name__ == "__main__":
    standard_cmds = {
        "install", "develop", "bdist_wheel", "sdist", "egg_info",
        "build", "dist_info", "clean", "editable_wheel", "check",
    }
    has_setuptools_arg = len(sys.argv) > 1 and any(
        arg in standard_cmds or arg.startswith("-") for arg in sys.argv[1:]
    )

    if is_build_tool() or has_setuptools_arg:
        _run_setuptools()
    else:
        main_installer()

