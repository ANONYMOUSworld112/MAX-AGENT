# Startup Baseline and Results

**Measured:** 2026-12-23
**Host:** Windows 10 build 26300 x64, Python 3.11.5

## Method

Used separate Python subprocesses to measure `python -c "import main"`. This measures module-import time before the UI enters its event loop. It does not measure `MAXUI` construction, first paint, API-key setup, `MaxLive` construction, Gemini connection, or time to first audio.

## Results

| State | Samples | Median / value |
|---|---:|---:|
| Before cleanup, cold `import main` | 1 | 3.3249 s |
| After cleanup, cold `import main` | 5 | 1.5737 s median; 1.2663–3.0693 s range |
| Before cleanup, isolated agent registry import + construction | 1 | 1.6667 s |

The post-cleanup median is about 53% below the single pre-cleanup sample. This comparison is directional because the baseline has one sample and cold process startup varied substantially. The measured agent registry import/construction path was removed entirely.

## Changes affecting startup

- Removed all 33 agent wrapper classes and the registry that imported and constructed them.
- Removed the unused agent intent router and agent fallback dispatch.
- Deferred Google Gemini, NumPy, sounddevice, gateway adapter, and screen-capture imports until after the HUD/API-key step or until screen/camera use.
- Replaced eager dependency imports in the preflight check with `find_spec` checks.

## Limits

MAX's first-run UI was launched and visually inspected. The full runtime was not initialized because no API key is configured; Gemini/audio post-key initialization and time to first response remain unmeasured. No CPU/RAM measurements were collected.
