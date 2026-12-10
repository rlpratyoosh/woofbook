import threading
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from underdog_woof import Woof

from .config import (
    AUDIO_SAMPLE_RATE,
    AVAILABLE_VOICES,
    DEFAULT_END_OF_SPEECH_THRESHOLD,
    DEFAULT_MAX_RETRIES,
    DEFAULT_MODEL_DIRECTORY,
    DEFAULT_MODEL_WEIGHTS_PATH,
    DEFAULT_PARAGRAPH_PAUSE_SECONDS,
    DEFAULT_SYNTHESIS_TEMPERATURE,
    DEFAULT_VOICE,
    resolve_weights_path,
)
from .weights import download_weights


class SynthesisCancelledError(RuntimeError):
    """Raised when audio synthesis is cancelled via a cooperative cancel_event."""


class TTSEngine:
    def __init__(
        self,
        model_weights_path: Optional[str | Path] = None,
        model_directory: str | Path = DEFAULT_MODEL_DIRECTORY,
        voice: str = DEFAULT_VOICE,
        temperature: float = DEFAULT_SYNTHESIS_TEMPERATURE,
        end_of_speech_threshold: float = DEFAULT_END_OF_SPEECH_THRESHOLD,
        max_retries: int = DEFAULT_MAX_RETRIES,
        weights_path: Optional[str | Path] = None,
        model_dir: Optional[str | Path] = None,
        temp: Optional[float] = None,
        eos: Optional[float] = None,
        retries: Optional[int] = None,
    ):
        explicit_weights = weights_path or model_weights_path
        if explicit_weights is not None:
            resolved_weights = Path(explicit_weights).expanduser().resolve()
        else:
            default_weights = Path(DEFAULT_MODEL_WEIGHTS_PATH).expanduser().resolve()
            resolved_weights = (
                default_weights if default_weights.exists() else resolve_weights_path()
            )

        self.model_weights_path = resolved_weights
        self.model_directory = Path(model_dir or model_directory).expanduser().resolve()
        self.voice = voice.lower()
        self.temperature = temp if temp is not None else temperature
        self.end_of_speech_threshold = eos if eos is not None else end_of_speech_threshold
        self.max_retries = retries if retries is not None else max_retries
        self.sample_rate = AUDIO_SAMPLE_RATE

        self.weights_path = self.model_weights_path
        self.model_dir = self.model_directory
        self.temp = self.temperature
        self.eos = self.end_of_speech_threshold
        self.retries = self.max_retries
        self.sr = self.sample_rate

        if self.voice not in AVAILABLE_VOICES:
            raise ValueError(
                f"Unknown voice '{self.voice}'. Choose from: {AVAILABLE_VOICES}"
            )

        if not self.model_weights_path.exists():
            if explicit_weights is not None:
                raise FileNotFoundError(
                    f"Model weights file not found at: {self.model_weights_path}. "
                    "Pass a valid path via --weights or WOOF_WEIGHTS_PATH."
                )
            self.model_weights_path = download_weights()
            self.weights_path = self.model_weights_path

        self.woof_model = Woof(
            weights=str(self.model_weights_path),
            voice=self.voice,
            temp=self.temperature,
            eos=self.end_of_speech_threshold,
            retries=self.max_retries,
            normalize=True,
        )
        self.woof = self.woof_model

    def generate_silence(self, duration_seconds: float) -> np.ndarray:
        frame_count = int(round(self.sample_rate * max(0.0, duration_seconds)))
        return np.zeros(frame_count, dtype=np.float32)

    def silence(self, seconds: float) -> np.ndarray:
        return self.generate_silence(seconds)

    def synthesize(
        self,
        text: str,
        random_seed: Optional[int] = None,
        seed: Optional[int] = None,
    ) -> np.ndarray:
        cleaned_text = text.strip()
        if not cleaned_text:
            return np.zeros(0, dtype=np.float32)

        effective_seed = random_seed if random_seed is not None else seed
        return self.woof_model(cleaned_text, seed=effective_seed)

    def synthesize_paragraphs(
        self,
        paragraphs: list[str],
        pause_duration_seconds: float = DEFAULT_PARAGRAPH_PAUSE_SECONDS,
        pause_seconds: Optional[float] = None,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> np.ndarray:
        effective_pause = pause_seconds if pause_seconds is not None else pause_duration_seconds
        synthesized_audio_segments = []
        silence_segment = self.generate_silence(effective_pause)
        total_paragraphs = len(paragraphs)

        for paragraph_index, paragraph_text in enumerate(paragraphs, start=1):
            if cancel_event is not None and cancel_event.is_set():
                raise SynthesisCancelledError("Synthesis cancelled by caller.")

            cleaned_paragraph = paragraph_text.strip()
            if not cleaned_paragraph:
                continue

            if progress_callback:
                progress_callback(paragraph_index, total_paragraphs, cleaned_paragraph)

            paragraph_audio = self.synthesize(cleaned_paragraph)

            if cancel_event is not None and cancel_event.is_set():
                raise SynthesisCancelledError("Synthesis cancelled by caller.")

            if len(paragraph_audio) > 0:
                synthesized_audio_segments.append(paragraph_audio)
                if paragraph_index < total_paragraphs and len(silence_segment) > 0:
                    synthesized_audio_segments.append(silence_segment)

        if not synthesized_audio_segments:
            return np.zeros(0, dtype=np.float32)

        return np.concatenate(synthesized_audio_segments).astype(np.float32)
