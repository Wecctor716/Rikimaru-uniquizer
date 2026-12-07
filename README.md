<picture>
  <source media="(prefers-color-scheme: dark)" srcset="Rikimaru-logo-light.png">
  <img src="Rikimaru-logo-black-blue.png" alt="Rikimaru logo with a blue diagonal" width="420">
</picture>

# Rikimaru

[Русская версия](README.ru.md)

Desktop video processing and compression with batch and ZIP workflows, iPhone-style metadata, and built-in difference checks. Rikimaru brings the source, effects, metadata, export settings, and results into one window.

## What Rikimaru does

- **Process one video or many:** single-video, batch-copy, and ZIP workflows in the same desktop interface.
- **Control output size:** set a target size with automatic bitrate allocation and two-pass encoding.
- **Write detailed capture metadata:** iPhone-style QuickTime device, lens, GPS, iOS, UTC, and local-time fields while preserving video, media, and track durations.
- **Check the result:** VideoHash comparison can retry copies that are too similar to the source.
- **Tune picture and sound:** time-varying color, audio processing, noise, photo overlays, color correction, scaling, FPS, trimming, pitch, GOP, and bitrate controls.
- **Stay in control:** cancel background jobs, keep settings between sessions, and switch between Russian and English.

## Desktop interface

![Rikimaru desktop interface with the black-and-blue logo](docs/ux/files-current.png)

On the **Files** page, choose a single video, multiple copies, or a ZIP archive. Select the source and output location, configure the processing options, and click the action button at the bottom of the window.

Target-size compression is available from **Export**. It works for single videos, batch mode, and videos inside ZIP archives. A limit that is too small for the clip duration and selected audio bitrate is rejected.

Keyboard shortcuts:

- `⌘O` / `Ctrl+O` — choose a source.
- `⌘Enter` / `Ctrl+Enter` — start processing.
- `⌘L` / `Ctrl+L` — open the activity log.
- `Escape` — stop the current job.
- Tab, Enter, and Space — keyboard navigation and activation.

The minimum window size is 860×640. File probing and processing run in the background. The activity log keeps the latest 2,000 lines, and settings are disabled while a job is running.

## Installation

Python 3.10+ and FFmpeg (including `ffprobe`) are required.

### macOS

Install Python 3.10+ and [Homebrew](https://brew.sh/), then run:

```bash
brew install ffmpeg
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

### Windows

Install Python 3.10+ from [python.org](https://www.python.org/downloads/windows/) and enable **Add Python to PATH** during setup. Install FFmpeg, for example in PowerShell. A detailed Russian guide is available in [docs/WINDOWS_RU.md](docs/WINDOWS_RU.md):

```powershell
winget install Gyan.FFmpeg.Shared
```

Open a new PowerShell window in the project folder and run:

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

Verify FFmpeg with `ffmpeg -version` and `ffprobe -version`. If Windows cannot find these commands, restart PowerShell or add FFmpeg's `bin` folder to `PATH`.

ExifTool is only required for the legacy metadata mode when **Use iPhone metadata structure** is disabled. Install it with `brew install exiftool` on macOS, or download it and add its folder to `PATH` on Windows.

The GUI requires a Python build with Tk support. Check it with `python -c "import tkinter"`. If you see `No module named '_tkinter'`, install a Python distribution that includes Tk; installing `customtkinter` alone is not enough.

## Project structure

```text
main.py                desktop application entry point
core/                  processing pipeline and media logic
ui/                    CustomTkinter window and components
utils/                 constants and helpers
tests/                 unit and GUI tests
```

The processing layer does not depend on the window: `core.pipeline.Pipeline` accepts a settings snapshot plus logging and progress callbacks.

## Tests

```bash
python -m unittest discover -s tests -t .
```

Tests that require FFmpeg are skipped when FFmpeg is unavailable. GUI tests can be run separately in a graphical session:

```bash
RUN_GUI_TESTS=1 python -m unittest discover -s tests -t .
```

See [docs/ux/README.md](docs/ux/README.md) for UI test results and reference screenshots.

## Settings location

`~/.config/video-unique-pro/settings.json` on Linux and macOS, or `%APPDATA%\video-unique-pro\settings.json` on Windows. File paths are not persisted. Delete this file to restore default settings.
