"""Backwards-compatibility shim for legacy imports of ``actions.dev_agent``.

The active tool is ``actions/project_builder.py`` (``project_builder``). No
module-level ``TOOL`` dict is exported here so ``core/action_loader.py``
discovers only the unified single-assistant ``project_builder`` capability.
"""
from __future__ import annotations

from actions.project_builder import (  # noqa: F401
    API_CONFIG_PATH,
    BASE_DIR,
    MAX_FIX_ATTEMPTS,
    MODEL_PLANNER,
    MODEL_WRITER,
    PROJECTS_DIR,
    RateLimitError,
    _build_project,
    _classify_error,
    _fix_files,
    _get_api_key,
    _get_model,
    _has_error,
    _install_dependencies,
    _is_rate_limit,
    _open_vscode,
    _parse_traceback,
    _plan_project,
    _resolve_project_dir,
    _run_project,
    _strip_fences,
    _try_auto_install,
    _write_file,
    build_project,
    dev_agent,
    get_base_dir,
    project_builder,
)

__all__ = [
    "RateLimitError",
    "_build_project",
    "_get_api_key",
    "_get_model",
    "build_project",
    "dev_agent",
    "project_builder",
]
