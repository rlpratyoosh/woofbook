# 🐶 Woofbook

A lightweight, cross-platform Python CLI tool that converts `.pdf` books into chapterized audiobooks on Windows, macOS, and Linux using the [Underdog-Woof](https://huggingface.co/ConwayResearch/Underdog-Woof) text-to-speech model by Conway Research.

> [!NOTE]
> **About This Project**: This project was created with the help of AI as a personal fun project. Contributions, feedback, and pull requests are warmly welcomed!

---

## ✨ Features

- **Cross-Platform & Self-Contained**:
  - Runs natively on **Windows, macOS, and Linux** with no manual `poppler-utils` or `ffmpeg` installation required (`pypdfium2` and `imageio-ffmpeg` bundle PDFium and FFmpeg automatically).
  - Works from **any working directory** once installed as a CLI command (`woofbook`).
- **Automatic PDF Text Cleaning**:
  - Automatically rejoins hyphenated words split across line wraps (`extra-` + `ordinary` $\rightarrow$ `extraordinary`) while preserving intentional compound hyphens.
  - Cleans headers, footers, standalone page numbers, and typographic ligatures (`ﬁ` $\rightarrow$ `fi`, `—` $\rightarrow$ `--`).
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

- **Python**: **3.11 or higher**

No external OS binaries are required: PDF extraction uses `pypdfium2`, and MP3/M4B audio encoding uses a system `ffmpeg` if available on `PATH` or falls back automatically to the bundled `imageio-ffmpeg` binary.

---

## 🚀 Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/rlpratyoosh/woofbook.git
cd woofbook
```

### 2. Install `woofbook`

Using a virtual environment (Linux / macOS / Windows):

```bash
python -m venv env
# Linux / macOS:
source env/bin/activate
# Windows (PowerShell):
# .\env\Scripts\Activate.ps1

pip install -e .
```

Or install as an isolated global CLI tool with `pipx` or `uv`:

```bash
pipx install .
# or:
uv tool install .
```

### 3. Generate an Audiobook

The quantized model weights (`woof_int8.npz`, ~39 MB) are bundled in the repository. Once installed, you can run `woofbook` from **any** directory:

```bash
# Convert any PDF from anywhere
woofbook /path/to/my_book.pdf

# Or test with the bundled sample PDF inside the repo
woofbook books/sample_book.pdf

# Or run directly via main.py without installing entrypoints
python main.py books/sample_book.pdf
```

Output files are saved in `output/<book_title>/` inside your current working directory (unless `-o` / `--output-dir` or `config.toml` specifies another path).

---

## ⚙️ Configuration (`config.toml`) & Asset Resolution

`config.toml` is **optional**—Woofbook provides built-in defaults when no config file is present. When searching for configuration, Woofbook checks in order:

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

### Model Weights Resolution (`woof_int8.npz`)
Woofbook resolves `woof_int8.npz` in the following priority order:
1. `--weights <path>` CLI flag, `WOOF_WEIGHTS_PATH` env var, or `weights_path` in an active `config.toml`
2. Frozen bundle directory (`sys._MEIPASS`, when packaged)
3. Bundled package resource or repository root (`woof_int8.npz`)
4. OS user cache directory (`platformdirs.user_cache_dir("woofbook")/woof_int8.npz`)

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

The test suite includes 56 unit and integration tests covering all modules:

```bash
# Run using the cross-platform test runner
python run_tests.py

# Or using unittest directly
python -m unittest discover -s tests -p "test_*.py" -v
```

---

## 📁 Directory Structure

```
woofbook/
├── books/                        # Sample input PDF files
│   └── sample_book.pdf
├── underdog_woof/                # Bundled CPU-only NumPy TTS engine & lexicon
│   ├── __init__.py
│   ├── __main__.py
│   ├── normalize.py
│   ├── respell.py
│   ├── respell.tsv
│   ├── runtime.py
│   └── textsplit.py
├── woofbook/                     # Core library & CLI package
│   ├── __init__.py
│   ├── cli.py                    # CLI entrypoint (`woofbook`)
│   ├── config.py                 # Configuration loader
│   ├── config_parser.py          # TOML config & asset path resolver
│   ├── pdf_extractor.py          # pypdfium2 extraction, de-hyphenation & chapter detection
│   ├── tts_engine.py             # Underdog-Woof model wrapper
│   ├── audio_exporter.py         # FFmpeg / imageio-ffmpeg / Wave encoding & merging
│   ├── checkpoint_manager.py     # Portable checkpoint tracker
│   └── pipeline.py               # End-to-end pipeline coordinator
├── tests/                        # Test suite (56 unit & integration tests)
├── config.toml                   # Example / default configuration file
├── main.py                       # Thin script wrapper for `woofbook.cli:main`
├── pyproject.toml                # PEP 621 package metadata & `woofbook` script entrypoint
├── requirements.txt              # Python dependencies
├── run_tests.py                  # Cross-platform test runner
├── woof_int8.npz                 # Bundled Underdog-Woof quantized weights (~39 MB)
├── .gitignore                    # Git ignore file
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
