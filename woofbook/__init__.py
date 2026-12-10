from importlib.metadata import PackageNotFoundError, version as _package_version

from .audio_exporter import AudioExporter
from .checkpoint_manager import CheckpointManager
from .config import (
    ACTIVE_CONFIGURATION,
    AUDIO_SAMPLE_RATE,
    AVAILABLE_VOICES,
    DEFAULT_AUDIO_BITRATE,
    DEFAULT_AUDIO_OUTPUT_DIRECTORY,
    DEFAULT_BOOKS_DIRECTORY,
    DEFAULT_CHAPTER_PAUSE_SECONDS,
    DEFAULT_MODEL_DIRECTORY,
    DEFAULT_MODEL_WEIGHTS_PATH,
    DEFAULT_OUTPUT_FORMAT,
    DEFAULT_PARAGRAPH_PAUSE_SECONDS,
    DEFAULT_VOICE,
    SAMPLE_RATE,
    reload_configuration,
)
from .config_parser import (
    AudiobookConfiguration,
    WoofbookConfiguration,
    find_config_toml_path,
    get_weights_search_paths,
    parse_config_toml,
    resolve_weights_path,
)
from .pdf_extractor import Chapter, PDFExtractor
from .pipeline import AudiobookPipeline, WoofbookPipeline, sanitize_filename
from .tts_engine import SynthesisCancelledError, TTSEngine
from .weights import (
    DEFAULT_WEIGHTS_URL,
    WEIGHTS_SHA256,
    WeightsDownloadError,
    download_weights,
    get_cached_weights_path,
)

try:
    __version__ = _package_version("woofbook")
except PackageNotFoundError:
    __version__ = "0.3.0"

__all__ = [
    "__version__",
    "WoofbookPipeline",
    "AudiobookPipeline",
    "PDFExtractor",
    "Chapter",
    "SynthesisCancelledError",
    "TTSEngine",
    "AudioExporter",
    "CheckpointManager",
    "sanitize_filename",
    "WoofbookConfiguration",
    "AudiobookConfiguration",
    "find_config_toml_path",
    "get_weights_search_paths",
    "parse_config_toml",
    "resolve_weights_path",
    "reload_configuration",
    "ACTIVE_CONFIGURATION",
    "AVAILABLE_VOICES",
    "DEFAULT_VOICE",
    "DEFAULT_OUTPUT_FORMAT",
    "DEFAULT_AUDIO_BITRATE",
    "DEFAULT_PARAGRAPH_PAUSE_SECONDS",
    "DEFAULT_CHAPTER_PAUSE_SECONDS",
    "DEFAULT_MODEL_DIRECTORY",
    "DEFAULT_MODEL_WEIGHTS_PATH",
    "DEFAULT_BOOKS_DIRECTORY",
    "DEFAULT_AUDIO_OUTPUT_DIRECTORY",
    "AUDIO_SAMPLE_RATE",
    "SAMPLE_RATE",
    "DEFAULT_WEIGHTS_URL",
    "WEIGHTS_SHA256",
    "WeightsDownloadError",
    "download_weights",
    "get_cached_weights_path",
]
