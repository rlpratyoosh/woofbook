# 🐶 Woofbook (`v0.3.0`)

A lightweight, cross-platform audiobook generator and local browser app that converts `.pdf` books into chapterized audiobooks on Windows, macOS, and Linux using the [Underdog-Woof](https://huggingface.co/ConwayResearch/Underdog-Woof) text-to-speech model by Conway Research.

> [!NOTE]
> **About This Project**: This project was created with the help of AI as a personal fun project. Contributions, feedback, and pull requests are warmly welcomed!

---

## ✨ Features

- **Cross-Platform & Self-Contained**:
  - Runs natively on **Windows, macOS, and Linux** with no manual `poppler-utils` or `ffmpeg` installation required (`pypdfium2` and `imageio-ffmpeg` bundle PDFium and FFmpeg automatically).
  - Includes both the **`woofbook` CLI** and **`woofbook-server`**, a local single-page browser UI (`http://127.0.0.1:<port>`) with zero login required.
  - Works from **any working directory** once installed.
- **Local Browser UI (`woofbook-server`)**:
  - Autumn Day (Light Mode) and Sky-Blue Night (Dark Mode) Liquid Glass interface with zero external CDN dependencies.
  - Interactive model load/unload (`woof_int8.npz` reused across conversions in RAM), PDF drag-and-drop upload or local file path inspection, live SSE chapter/paragraph progress, cooperative cancellation, master audio or chapter ZIP download, and explicit **Shutdown Server** exit.
- **Automatic PDF Text Cleaning**:
  - Automatically rejoins hyphenated words split across line wraps (`extra-` + `ordinary` -> `extraordinary`) while preserving intentional compound hyphens.
  - Cleans headers, footers, standalone page numbers, and typographic ligatures (`ﬁ` -> `fi`, typographic dashes -> `--`).
  - Preserves paragraphs and dialogue flow.
- **Smart Chapter Detection**:
  - Automatically discovers chapters (`Chapter 1`, `CHAPTER IV`, `Prologue`, etc.).
  - Generates individual audio tracks for each chapter (`Chapter_01_....mp3`, `Chapter_02_....mp3`).
  - Merges all chapters into a seamless master audiobook (`<Book_Title>_complete.mp3`).
- **Portable Resumption & Checkpointing**:
  - Automatically caches completed chapters using relative paths in `.checkpoint.json`. If cancelled, interrupted, or moved across directories, re-running resumes from the unfinished chapter without re-generating previous audio.
- **Configurable Pacing & Silence**:
  - Natural silence intervals between paragraphs (default: `0.45s`) and chapters (default: `2.0s`).
- **Multiple Voices & Formats**:
  - Built-in voices: `juno` (default) and `mira`.
  - Audio formats: `mp3` (default, 128 kbps), `wav` (uncompressed 24 kHz), and `m4b`.
- **Optional Configuration (`config.toml`)**:
  - Works out of the box with built-in defaults, or customize parameters via `config.toml`.

---

## 📋 Prerequisites

- **Python CLI install**: **Python 3.11 or higher** (or `uv` / `pipx`).
- **Standalone binary install**: **Zero prerequisites** (Python, NumPy, PDFium, FFmpeg, and the TTS weights are all bundled).

No external OS binaries (`poppler-utils` or system `ffmpeg`) are required: PDF extraction uses `pypdfium2`, and MP3/M4B audio encoding uses a system `ffmpeg` if available on `PATH` or falls back automatically to the bundled `imageio-ffmpeg` binary.

---

## 🚀 Installation & Quick Start

### Option A: Python CLI & Local Server (`uv` / `pipx` from GitHub)

Install `woofbook` and `woofbook-server` directly from GitHub as isolated global tools (works identically on Windows, macOS, and Linux):

```bash
# Using uv
uv tool install git+https://github.com/rlpratyoosh/woofbook

# Or using pipx
pipx install git+https://github.com/rlpratyoosh/woofbook.git
```

The Python package wheel is slim (< 2 MB). On first synthesis, first web model load, or via `woofbook --download-weights`, Woofbook automatically downloads and SHA-256 verifies `woof_int8.npz` (~39 MB) into your OS user cache directory.

### Option B: Standalone Desktop Archives (GitHub Releases | Zero Python Required)

Download the pre-built archive for your platform from [GitHub Releases](https://github.com/rlpratyoosh/woofbook/releases) (or the [Woofbook Landing Page](https://rlpratyoosh.github.io/woofbook/)). Each archive extracts a single `woofbook/` directory containing **both** executables (`woofbook-server` for the local web UI and `woofbook` for the CLI) sharing bundled Python, PDFium, FFmpeg, and `woof_int8.npz`:

- **Linux (`x86_64`)** | `woofbook-linux-x86_64.tar.gz`:
  ```bash
  tar -xzf woofbook-linux-x86_64.tar.gz
  ./woofbook/woofbook-server          # Local browser UI
  ./woofbook/woofbook /path/to/my_book.pdf
  ```
- **macOS (`arm64` Apple Silicon / `x86_64` Intel)** | `woofbook-macos-arm64.tar.gz` or `woofbook-macos-x86_64.tar.gz`:
  Because the binaries are currently unsigned, clear the Gatekeeper quarantine attribute once after extracting:
  ```bash
  tar -xzf woofbook-macos-arm64.tar.gz
  xattr -cr woofbook
  ./woofbook/woofbook-server          # Local browser UI
  ./woofbook/woofbook /path/to/my_book.pdf
  ```
- **Windows (`x86_64`)** | `woofbook-windows-x86_64.zip`:
  Extract the `.zip` archive and double-click `woofbook\woofbook-server.exe` to open the browser UI, or run `woofbook\woofbook.exe path\to\my_book.pdf` from PowerShell. Because the executables are currently unsigned, Windows SmartScreen may show a warning on first run: click **More info** -> **Run anyway**.

### Option C: From Source (Development)

```bash
git clone https://github.com/rlpratyoosh/woofbook.git
cd woofbook

python -m venv env
# Linux / macOS:
source env/bin/activate
# Windows (PowerShell):
# .\env\Scripts\Activate.ps1

pip install -e .
```

### Launch the Local Browser UI (`woofbook-server`)

```bash
# Start local server on an ephemeral 127.0.0.1 port and open your browser
woofbook-server

# Optional flags for debugging
woofbook-server --port 8765 --no-browser
```

The terminal prints the authenticated `http://127.0.0.1:<port>/auth?token=...` URL in case you close your tab. Use the **Shutdown Server** button in the web UI to stop the process cleanly.

### Generate an Audiobook via CLI (`woofbook`)

Once installed, you can run `woofbook` from **any** working directory:

```bash
# Convert any PDF from anywhere
woofbook /path/to/my_book.pdf

# Or test with the bundled sample PDF inside the repo
woofbook books/sample_book.pdf

# Or run directly via main.py from source
python main.py books/sample_book.pdf
```

Output files are saved in `output/<book_title>/` inside your current working directory (unless `-o` / `--output-dir` or `config.toml` specifies another path).

---

## ⚙️ Configuration (`config.toml`) & Weights Caching

`config.toml` is **optional**: Woofbook provides built-in defaults when no config file is present. When searching for configuration, Woofbook checks in order:

1. Explicit `--config <path>` CLI argument
2. `WOOFBOOK_CONFIG_FILE` (or `AUDIOBOOK_CONFIG_FILE`) environment variable
3. `./config.toml` in the current working directory
4. User config directory (`platformdirs.user_config_dir("woofbook")/config.toml`)
5. Built-in defaults

Example `config.toml`:

```toml
[model]
model_directory = "./"
weights_path = "./woof_int8.npz"
voice = "juno"
temperature = 0.5
end_of_speech_threshold = 0.9
max_retries = 3

[audio]
format = "mp3"
bitrate = "128k"
sample_rate = 24000
paragraph_pause_seconds = 0.45
chapter_pause_seconds = 2.0

[paths]
books_directory = "books"
audio_output_directory = "output"
```

You can also specify a custom configuration file at runtime:
```bash
woofbook /path/to/my_book.pdf --config custom_config.toml
```

### Model Weights Resolution & Caching (`woof_int8.npz`)
Woofbook resolves `woof_int8.npz` in the following priority order:
1. `--weights <path>` CLI flag, `WOOF_WEIGHTS_PATH` env var, or `weights_path` in an active `config.toml`
2. Frozen bundle directory (`sys._MEIPASS`, inside standalone release binaries)
3. Bundled package resource or repository root (`woof_int8.npz`)
4. OS user cache directory (`platformdirs.user_cache_dir("woofbook")/woof_int8.npz`):
   - **Linux**: `~/.cache/woofbook/woof_int8.npz`
   - **macOS**: `~/Library/Caches/woofbook/woof_int8.npz`
   - **Windows**: `%LOCALAPPDATA%\woofbook\Cache\woof_int8.npz`
5. **First-run auto-download**: For slim `uv`/`pipx` installs from GitHub, if `woof_int8.npz` is not present locally, Woofbook downloads it to the cache directory and verifies its SHA-256 checksum automatically.

**Pre-fetch, mirror, or offline usage**:
```bash
# Pre-fetch and verify weights without converting a book
woofbook --download-weights

# Force re-download from a custom mirror URL
WOOFBOOK_WEIGHTS_URL="https://example.com/woof_int8.npz" woofbook --download-weights --force

# Run completely offline with a local weights file
woofbook my_book.pdf --weights /path/to/woof_int8.npz
```

---

## 🛠️ CLI Options & Usage Examples

### Inspect Chapters Before Synthesizing
Preview detected chapters, word counts, and page ranges without generating audio:
```bash
woofbook my_book.pdf --list-chapters
```

### Dry Run (Review Extracted Text)
Extract and clean text from the PDF into a preview `.txt` file without audio synthesis:
```bash
woofbook my_book.pdf --dry-run
```

### Choose Voice
Switch between `juno` (default) and `mira`:
```bash
woofbook my_book.pdf --voice mira
```

### Convert Specific Page Ranges
Test a specific range or skip introductory front matter:
```bash
woofbook my_book.pdf --start-page 10 --end-page 25
```

### Choose Audio Format & Bitrate
```bash
# Uncompressed WAV output
woofbook my_book.pdf --format wav

# High quality MP3
woofbook my_book.pdf --format mp3 --bitrate 192k

# M4B Audiobook format
woofbook my_book.pdf --format m4b
```

### Custom Pauses
Customize silence duration between paragraphs and chapters:
```bash
woofbook my_book.pdf --paragraph-pause 0.5 --chapter-pause 2.5
```

### Force Regeneration
Rebuild all chapters from scratch, ignoring existing checkpoints:
```bash
woofbook my_book.pdf --force
```

### Disable Complete File Merging
Keep individual chapter files only:
```bash
woofbook my_book.pdf --no-merge
```

---

## 🧪 Running Tests

The test suite covers all modules:

```bash
# Run with pytest
pytest -v

# Or using the standard library runner
python run_tests.py
```

---

## 📁 Directory Structure

```
woofbook/
├── .github/workflows/            # CI & multi-platform Release workflows
│   ├── ci.yml
│   └── release.yml
├── books/                        # Sample input PDF files
│   └── sample_book.pdf
├── docs/                         # GitHub Pages static landing page
│   ├── app.js
│   ├── favicon.svg
│   ├── index.html
│   ├── scene.svg
│   └── styles.css
├── packaging/                    # Dual-executable PyInstaller --onedir spec & shims
│   ├── entry_cli.py
│   ├── entry_server.py
│   └── woofbook.spec
├── scripts/                      # Build & smoke-test helper scripts
│   ├── build_binary.py
│   └── smoke_test_binary.py
├── underdog_woof/                # Bundled CPU-only NumPy TTS engine & lexicon
│   ├── __init__.py
│   ├── __main__.py
│   ├── normalize.py
│   ├── respell.py
│   ├── respell.tsv
│   ├── runtime.py
│   └── textsplit.py
├── woofbook/                     # Core library, CLI & local web server
│   ├── __init__.py
│   ├── audio_exporter.py         # FFmpeg / imageio-ffmpeg / Wave encoding & merging
│   ├── checkpoint_manager.py     # Portable checkpoint tracker
│   ├── cli.py                    # CLI entrypoint (`woofbook`)
│   ├── config.py                 # Configuration loader
│   ├── config_parser.py          # TOML config & asset path resolver
│   ├── console.py                # Cross-platform UTF-8 / ANSI / ASCII console helpers
│   ├── pdf_extractor.py          # pypdfium2 extraction, de-hyphenation & chapter detection
│   ├── pipeline.py               # End-to-end pipeline coordinator
│   ├── tts_engine.py             # Underdog-Woof model wrapper
│   ├── weights.py                # Verified on-demand weights downloader
│   └── web/                      # FastAPI backend, launcher & Liquid Glass UI
│       ├── launcher.py           # Token auth launcher (`woofbook-server`)
│       ├── manager.py            # Thread-safe ModelManager & single-worker JobManager
│       ├── server.py             # FastAPI routes, SSE progress & static serving
│       └── static/               # Browser UI assets (`index.html`, `styles.css`, `app.js`, SVGs)
├── tests/                        # Unit & integration test suite
├── config.toml                   # Example / default configuration file
├── main.py                       # Thin script wrapper for `woofbook.cli:main`
├── MANIFEST.in                   # Source distribution include/exclude rules
├── pyproject.toml                # PEP 621 metadata & `woofbook` / `woofbook-server` scripts
├── requirements.txt              # Python dependencies
├── run_tests.py                  # Cross-platform test runner
├── woof_int8.npz                 # Underdog-Woof quantized weights (~39 MB, excluded from wheels)
├── .gitignore
└── README.md
```

---

## 🤝 Contributing & Community

This project was created with the help of AI as a personal fun project. Contributions, feature suggestions, bug reports, and pull requests are warmly welcomed!

- 🐛 Bug fixes and edge case reporting (e.g. unique PDF formatting)
- 💡 Ideas for improving chapter detection heuristics
- 🚀 Support for additional input formats (e.g. EPUB, MOBI)
- 📝 Documentation and example improvements

Feel free to open an issue or submit a pull request!

---

## 🙏 Acknowledgements

- [Underdog-Woof](https://huggingface.co/ConwayResearch/Underdog-Woof) by Conway Research for the compact, fast CPU-based text-to-speech model.
- [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) / PDFium for cross-platform PDF text and metadata extraction.
- [FFmpeg](https://ffmpeg.org/) & [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) for cross-platform audio processing and conversion.
