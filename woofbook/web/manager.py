import gc
import json
import mimetypes
import queue
import shutil
import threading
import time
import uuid
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from platformdirs import user_cache_dir

from woofbook.config import (
    AVAILABLE_VOICES,
    DEFAULT_AUDIO_BITRATE,
    DEFAULT_CHAPTER_PAUSE_SECONDS,
    DEFAULT_OUTPUT_FORMAT,
    DEFAULT_PARAGRAPH_PAUSE_SECONDS,
    DEFAULT_VOICE,
    resolve_weights_path,
)
from woofbook.pipeline import WoofbookPipeline, sanitize_filename
from woofbook.tts_engine import SynthesisCancelledError, TTSEngine
from woofbook.weights import download_weights

DEFAULT_JOB_TTL_SECONDS = 24 * 60 * 60
TERMINAL_JOB_STATUSES = frozenset({"completed", "cancelled", "failed"})


class ModelBusyError(RuntimeError):
    """Raised when an operation cannot proceed because synthesis is active."""


class JobNotFoundError(KeyError):
    """Raised when a requested job ID does not exist."""


class JobConflictError(RuntimeError):
    """Raised when a job action conflicts with its current state."""


def get_default_web_jobs_dir() -> Path:
    """Return an app-owned cache directory for web job workspaces (CWD-independent)."""
    jobs_dir = (Path(user_cache_dir("woofbook")) / "web_jobs").resolve()
    jobs_dir.mkdir(parents=True, exist_ok=True)
    return jobs_dir


class ModelManager:
    """Thread-safe lifecycle manager for the resident Underdog-Woof TTSEngine."""

    def __init__(self, is_busy_fn: Optional[Callable[[], bool]] = None):
        self._state_lock = threading.Lock()
        self._inference_lock = threading.Lock()
        self._is_busy_fn = is_busy_fn
        self._state: str = "unloaded"
        self._engine: Optional[TTSEngine] = None
        self._voice: Optional[str] = None
        self._weights_path: Optional[Path] = None
        self._error: Optional[str] = None

    def set_busy_checker(self, is_busy_fn: Callable[[], bool]) -> None:
        self._is_busy_fn = is_busy_fn

    @property
    def inference_lock(self) -> threading.Lock:
        return self._inference_lock

    def _is_busy(self) -> bool:
        return bool(self._is_busy_fn and self._is_busy_fn())

    def status(self) -> Dict[str, Any]:
        with self._state_lock:
            weights_path = self._weights_path
            weights_cached = bool(
                (weights_path and weights_path.exists())
                or resolve_weights_path().exists()
            )
            return {
                "state": self._state,
                "voice": self._voice,
                "weights_path": str(weights_path) if weights_path else None,
                "weights_cached": weights_cached,
                "error": self._error,
            }

    def load(
        self,
        voice: str = DEFAULT_VOICE,
        weights_path: Optional[str | Path] = None,
    ) -> Dict[str, Any]:
        normalized_voice = (voice or DEFAULT_VOICE).strip().lower()
        if normalized_voice not in AVAILABLE_VOICES:
            raise ValueError(
                f"Unknown voice '{normalized_voice}'. Choose from: {AVAILABLE_VOICES}"
            )

        if self._is_busy():
            raise ModelBusyError("Cannot reload model while a synthesis job is running.")

        with self._inference_lock:
            if self._is_busy():
                raise ModelBusyError("Cannot reload model while a synthesis job is running.")

            explicit_path = Path(weights_path).expanduser().resolve() if weights_path else None
            if (
                self._engine is not None
                and self._state == "ready"
                and self._voice == normalized_voice
                and (explicit_path is None or explicit_path == self._weights_path)
            ):
                return self.status()

            try:
                if explicit_path is not None:
                    target_weights = explicit_path
                    if not target_weights.exists():
                        raise FileNotFoundError(
                            f"Model weights file not found at: {target_weights}"
                        )
                else:
                    candidate = resolve_weights_path()
                    if not candidate.exists():
                        with self._state_lock:
                            self._state = "downloading"
                            self._error = None
                        target_weights = download_weights()
                    else:
                        target_weights = candidate

                with self._state_lock:
                    self._state = "loading"
                    self._error = None

                engine = TTSEngine(
                    model_weights_path=target_weights,
                    voice=normalized_voice,
                )

                with self._state_lock:
                    self._engine = engine
                    self._voice = normalized_voice
                    self._weights_path = engine.model_weights_path
                    self._error = None
                    self._state = "ready"

            except Exception as exc:
                with self._state_lock:
                    self._engine = None
                    self._state = "error"
                    self._error = str(exc)
                raise

        return self.status()

    def ensure_engine(
        self,
        voice: str = DEFAULT_VOICE,
        weights_path: Optional[str | Path] = None,
    ) -> TTSEngine:
        """Return a loaded TTSEngine matching voice/weights, loading if needed.

        Caller must hold ``self.inference_lock`` or run inside the single worker.
        """
        normalized_voice = (voice or DEFAULT_VOICE).strip().lower()
        if normalized_voice not in AVAILABLE_VOICES:
            raise ValueError(
                f"Unknown voice '{normalized_voice}'. Choose from: {AVAILABLE_VOICES}"
            )
        explicit_path = Path(weights_path).expanduser().resolve() if weights_path else None

        with self._state_lock:
            if (
                self._engine is not None
                and self._state == "ready"
                and self._voice == normalized_voice
                and (explicit_path is None or explicit_path == self._weights_path)
            ):
                return self._engine

        if explicit_path is not None:
            target_weights = explicit_path
            if not target_weights.exists():
                raise FileNotFoundError(f"Model weights file not found at: {target_weights}")
        else:
            candidate = resolve_weights_path()
            if not candidate.exists():
                with self._state_lock:
                    self._state = "downloading"
                    self._error = None
                target_weights = download_weights()
            else:
                target_weights = candidate

        with self._state_lock:
            self._state = "loading"
            self._error = None

        try:
            engine = TTSEngine(
                model_weights_path=target_weights,
                voice=normalized_voice,
            )
        except Exception as exc:
            with self._state_lock:
                self._engine = None
                self._state = "error"
                self._error = str(exc)
            raise

        with self._state_lock:
            self._engine = engine
            self._voice = normalized_voice
            self._weights_path = engine.model_weights_path
            self._error = None
            self._state = "ready"
        return engine

    def unload(self) -> Dict[str, Any]:
        if self._is_busy():
            raise ModelBusyError("Cannot unload model while a synthesis job is running.")

        if not self._inference_lock.acquire(blocking=False):
            raise ModelBusyError("Cannot unload model while model load or synthesis is active.")
        try:
            if self._is_busy():
                raise ModelBusyError("Cannot unload model while a synthesis job is running.")
            with self._state_lock:
                self._engine = None
                self._voice = None
                self._error = None
                self._state = "unloaded"
            gc.collect()
        finally:
            self._inference_lock.release()

        return self.status()


@dataclass
class JobRecord:
    job_id: str
    pdf_path: Path
    workspace_dir: Path
    pdf_source: str
    pdf_filename: str
    voice: str = DEFAULT_VOICE
    audio_format: str = DEFAULT_OUTPUT_FORMAT
    audio_bitrate: str = DEFAULT_AUDIO_BITRATE
    paragraph_pause_seconds: float = DEFAULT_PARAGRAPH_PAUSE_SECONDS
    chapter_pause_seconds: float = DEFAULT_CHAPTER_PAUSE_SECONDS
    merge_master: bool = True
    weights_path: Optional[Path] = None
    status: str = "queued"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    finished_at: Optional[float] = None
    progress: Dict[str, Any] = field(
        default_factory=lambda: {
            "event": "queued",
            "chapter_index": 0,
            "total_chapters": 0,
            "chapter_title": "",
            "paragraph_index": 0,
            "total_paragraphs": 0,
            "percent": 0,
            "message": "Queued for processing",
        }
    )
    chapters: List[str] = field(default_factory=list)
    master_file: Optional[str] = None
    zip_file: Optional[str] = None
    error: Optional[str] = None
    cancel_event: threading.Event = field(default_factory=threading.Event)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "status": self.status,
            "pdf_source": self.pdf_source,
            "pdf_filename": self.pdf_filename,
            "voice": self.voice,
            "audio_format": self.audio_format,
            "merge_master": self.merge_master,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "finished_at": self.finished_at,
            "progress": dict(self.progress),
            "chapters": list(self.chapters),
            "master_file": self.master_file,
            "download_ready": self.status == "completed"
            and (bool(self.master_file) or bool(self.chapters)),
            "error": self.error,
        }


class JobManager:
    """Single-worker background job queue managing PDF-to-audiobook conversions."""

    def __init__(
        self,
        model_manager: ModelManager,
        jobs_root: Optional[Path] = None,
        ttl_seconds: float = DEFAULT_JOB_TTL_SECONDS,
    ):
        self.model_manager = model_manager
        self.jobs_root = (
            Path(jobs_root).resolve() if jobs_root is not None else get_default_web_jobs_dir()
        )
        self.jobs_root.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = ttl_seconds

        self._lock = threading.Lock()
        self._jobs: Dict[str, JobRecord] = {}
        self._subscribers: Dict[str, List[queue.Queue]] = {}
        self._active_job_id: Optional[str] = None
        self._queue: queue.Queue[Optional[str]] = queue.Queue()
        self._stop_event = threading.Event()

        self.model_manager.set_busy_checker(lambda: self.has_active_job())
        self.prune_expired_jobs()

        self._worker_thread = threading.Thread(
            target=self._worker_loop,
            name="woofbook-job-worker",
            daemon=True,
        )
        self._worker_thread.start()

    def has_active_job(self) -> bool:
        with self._lock:
            return self._active_job_id is not None

    def allocate_job_workspace(self) -> Tuple[str, Path]:
        self.prune_expired_jobs()
        job_id = uuid.uuid4().hex[:12]
        workspace_dir = (self.jobs_root / job_id).resolve()
        workspace_dir.mkdir(parents=True, exist_ok=True)
        self._write_job_marker(workspace_dir, job_id)
        return job_id, workspace_dir

    @staticmethod
    def _write_job_marker(workspace_dir: Path, job_id: str) -> None:
        marker_path = workspace_dir / ".job.json"
        try:
            marker_path.write_text(
                json.dumps({"job_id": job_id, "created_at": time.time()}),
                encoding="utf-8",
            )
        except OSError:
            pass

    def prune_expired_jobs(self) -> int:
        if self.ttl_seconds <= 0 or not self.jobs_root.exists():
            return 0

        now = time.time()
        removed = 0

        with self._lock:
            active_ids = {
                jid
                for jid, job in self._jobs.items()
                if job.status in ("queued", "running")
            }
            expired_in_memory = [
                jid
                for jid, job in self._jobs.items()
                if jid not in active_ids
                and (job.finished_at or job.updated_at) + self.ttl_seconds < now
            ]
            for jid in expired_in_memory:
                self._jobs.pop(jid, None)
                self._subscribers.pop(jid, None)

        for entry in self.jobs_root.iterdir():
            if not entry.is_dir():
                continue
            if entry.name in active_ids:
                continue
            marker = entry / ".job.json"
            target_stat = marker.stat() if marker.exists() else entry.stat()
            if target_stat.st_mtime + self.ttl_seconds < now:
                shutil.rmtree(entry, ignore_errors=True)
                removed += 1

        return removed

    def submit_job(
        self,
        *,
        job_id: str,
        workspace_dir: Path,
        pdf_path: Path,
        pdf_source: str,
        pdf_filename: str,
        voice: str = DEFAULT_VOICE,
        audio_format: str = DEFAULT_OUTPUT_FORMAT,
        audio_bitrate: str = DEFAULT_AUDIO_BITRATE,
        paragraph_pause_seconds: float = DEFAULT_PARAGRAPH_PAUSE_SECONDS,
        chapter_pause_seconds: float = DEFAULT_CHAPTER_PAUSE_SECONDS,
        merge_master: bool = True,
        weights_path: Optional[Path] = None,
    ) -> JobRecord:
        normalized_voice = (voice or DEFAULT_VOICE).strip().lower()
        if normalized_voice not in AVAILABLE_VOICES:
            raise ValueError(
                f"Unknown voice '{normalized_voice}'. Choose from: {AVAILABLE_VOICES}"
            )
        normalized_format = (audio_format or DEFAULT_OUTPUT_FORMAT).strip().lower().lstrip(".")
        if normalized_format not in ("mp3", "wav", "m4b"):
            raise ValueError(
                f"Unsupported audio format '{normalized_format}'. Choose from: mp3, wav, m4b"
            )

        record = JobRecord(
            job_id=job_id,
            pdf_path=Path(pdf_path).resolve(),
            workspace_dir=Path(workspace_dir).resolve(),
            pdf_source=pdf_source,
            pdf_filename=pdf_filename,
            voice=normalized_voice,
            audio_format=normalized_format,
            audio_bitrate=audio_bitrate,
            paragraph_pause_seconds=paragraph_pause_seconds,
            chapter_pause_seconds=chapter_pause_seconds,
            merge_master=merge_master,
            weights_path=weights_path,
        )

        with self._lock:
            self._jobs[job_id] = record
            self._subscribers[job_id] = []

        self._queue.put(job_id)
        return record

    def get_job(self, job_id: str) -> Dict[str, Any]:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                raise JobNotFoundError(f"Job '{job_id}' not found.")
            return record.to_dict()

    def subscribe(self, job_id: str) -> Tuple[Dict[str, Any], queue.Queue]:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                raise JobNotFoundError(f"Job '{job_id}' not found.")
            sub_queue: queue.Queue = queue.Queue()
            snapshot = record.to_dict()
            if record.status in TERMINAL_JOB_STATUSES:
                sub_queue.put(None)
            else:
                self._subscribers.setdefault(job_id, []).append(sub_queue)
            return snapshot, sub_queue

    def unsubscribe(self, job_id: str, sub_queue: queue.Queue) -> None:
        with self._lock:
            subs = self._subscribers.get(job_id)
            if subs and sub_queue in subs:
                subs.remove(sub_queue)

    def _publish_snapshot(self, job_id: str, terminal: bool = False) -> None:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                return
            snapshot = record.to_dict()
            subs = list(self._subscribers.get(job_id, []))
        for sub_queue in subs:
            sub_queue.put(snapshot)
            if terminal:
                sub_queue.put(None)

    def cancel_job(self, job_id: str) -> Dict[str, Any]:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                raise JobNotFoundError(f"Job '{job_id}' not found.")
            if record.status in TERMINAL_JOB_STATUSES:
                return record.to_dict()

            record.cancel_event.set()
            record.updated_at = time.time()
            if record.status == "queued":
                record.status = "cancelled"
                record.finished_at = record.updated_at
                record.progress = {
                    **record.progress,
                    "event": "cancelled",
                    "message": "Cancelled before starting",
                }
                terminal = True
            else:
                record.progress = {
                    **record.progress,
                    "message": "Cancelling after current paragraph...",
                }
                terminal = False

        self._publish_snapshot(job_id, terminal=terminal)
        return self.get_job(job_id)

    def cancel_all(self) -> None:
        with self._lock:
            active_ids = [
                jid
                for jid, rec in self._jobs.items()
                if rec.status not in TERMINAL_JOB_STATUSES
            ]
        for jid in active_ids:
            self.cancel_job(jid)

    def delete_job(self, job_id: str) -> None:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                raise JobNotFoundError(f"Job '{job_id}' not found.")
            if record.status in ("queued", "running"):
                raise JobConflictError(
                    f"Cannot delete job '{job_id}' while status is '{record.status}'. Cancel it first."
                )
            workspace_dir = record.workspace_dir
            self._jobs.pop(job_id, None)
            self._subscribers.pop(job_id, None)

        shutil.rmtree(workspace_dir, ignore_errors=True)

    def get_download_artifact(
        self, job_id: str, bundle_zip: bool = False
    ) -> Tuple[Path, str, str]:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                raise JobNotFoundError(f"Job '{job_id}' not found.")
            if record.status != "completed":
                raise JobConflictError(
                    f"Job '{job_id}' is not completed (current status: '{record.status}')."
                )
            master_file = Path(record.master_file) if record.master_file else None
            chapter_files = [Path(p) for p in record.chapters if Path(p).exists()]
            workspace_dir = record.workspace_dir
            cached_zip = Path(record.zip_file) if record.zip_file else None
            base_slug = sanitize_filename(Path(record.pdf_filename).stem)

        needs_zip = bundle_zip or (
            (master_file is None or not master_file.exists()) and len(chapter_files) > 1
        )

        if needs_zip:
            files_to_pack = list(chapter_files)
            if master_file and master_file.exists() and master_file not in files_to_pack:
                files_to_pack.append(master_file)
            if not files_to_pack:
                raise FileNotFoundError("No generated audio files found for job.")

            zip_path = cached_zip or (workspace_dir / f"{base_slug}_audiobook.zip")
            if not zip_path.exists():
                with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                    for audio_path in files_to_pack:
                        zf.write(audio_path, arcname=audio_path.name)
                with self._lock:
                    if job_id in self._jobs:
                        self._jobs[job_id].zip_file = str(zip_path)
            return zip_path, zip_path.name, "application/zip"

        target_file: Optional[Path] = None
        if master_file and master_file.exists():
            target_file = master_file
        elif chapter_files:
            target_file = chapter_files[0]

        if target_file is None or not target_file.exists():
            raise FileNotFoundError("Generated audio artifact not found.")

        guessed_type, _ = mimetypes.guess_type(target_file.name)
        media_type = guessed_type or "application/octet-stream"
        return target_file, target_file.name, media_type

    def shutdown(self, timeout_seconds: float = 2.0) -> None:
        self._stop_event.set()
        self.cancel_all()
        self._queue.put(None)
        if self._worker_thread.is_alive():
            self._worker_thread.join(timeout=timeout_seconds)

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            job_id = self._queue.get()
            if job_id is None:
                self._queue.task_done()
                break

            try:
                self._run_job(job_id)
            finally:
                self._queue.task_done()

    def _run_job(self, job_id: str) -> None:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                return
            if record.cancel_event.is_set() or record.status == "cancelled":
                record.status = "cancelled"
                record.finished_at = time.time()
                self._publish_snapshot(job_id, terminal=True)
                return
            record.status = "running"
            record.updated_at = time.time()
            record.progress = {
                **record.progress,
                "event": "preparing",
                "message": "Loading model and extracting PDF...",
            }
            self._active_job_id = job_id

        self._publish_snapshot(job_id)

        def on_event(event: Dict[str, Any]) -> None:
            event_name = event.get("event", "")
            with self._lock:
                rec = self._jobs.get(job_id)
                if rec is None:
                    return
                rec.updated_at = time.time()
                progress = dict(rec.progress)
                progress["event"] = event_name
                for key in (
                    "chapter_index",
                    "total_chapters",
                    "chapter_title",
                    "paragraph_index",
                    "total_paragraphs",
                    "percent",
                ):
                    if key in event:
                        progress[key] = event[key]

                if event_name == "started":
                    progress["message"] = (
                        f"Extracted {event.get('total_chapters', 0)} chapter(s)"
                    )
                elif event_name == "chapter_started":
                    progress["paragraph_index"] = 0
                    progress["percent"] = 0
                    progress["message"] = (
                        f"Synthesizing Chapter {event.get('chapter_index')}/"
                        f"{event.get('total_chapters')}: {event.get('chapter_title')}"
                    )
                elif event_name == "paragraph_progress":
                    progress["message"] = (
                        f"Chapter {event.get('chapter_index')}/{event.get('total_chapters')} "
                        f"- {event.get('percent', 0)}%"
                    )
                elif event_name == "chapter_completed":
                    progress["percent"] = 100
                    progress["message"] = (
                        f"Completed Chapter {event.get('chapter_index')}/"
                        f"{event.get('total_chapters')}"
                    )
                elif event_name == "merging":
                    progress["message"] = "Merging chapters into master audiobook..."
                elif event_name == "completed":
                    progress["percent"] = 100
                    progress["message"] = "Audiobook ready for download"
                elif event_name == "cancelled":
                    progress["message"] = "Generation cancelled"
                elif event_name == "error":
                    progress["message"] = event.get("error", "Generation failed")

                rec.progress = progress

            # Terminal events are published once status/artifacts are finalized below.
            if event_name not in ("completed", "cancelled", "error"):
                self._publish_snapshot(job_id)

        try:
            with self.model_manager.inference_lock:
                engine = self.model_manager.ensure_engine(
                    voice=record.voice,
                    weights_path=record.weights_path,
                )
                output_dir = record.workspace_dir / "output"
                pipeline = WoofbookPipeline(
                    pdf_path=record.pdf_path,
                    output_directory=output_dir,
                    voice=record.voice,
                    audio_format=record.audio_format,
                    audio_bitrate=record.audio_bitrate,
                    paragraph_pause_seconds=record.paragraph_pause_seconds,
                    chapter_pause_seconds=record.chapter_pause_seconds,
                    tts_engine=engine,
                )
                result = pipeline.run(
                    merge_master=record.merge_master,
                    event_callback=on_event,
                    cancel_event=record.cancel_event,
                )

            with self._lock:
                rec = self._jobs.get(job_id)
                if rec is not None:
                    now = time.time()
                    rec.updated_at = now
                    rec.finished_at = now
                    if result.get("status") == "success":
                        rec.status = "completed"
                        rec.chapters = [str(p) for p in result.get("chapters", [])]
                        master = result.get("master_file")
                        rec.master_file = str(master) if master else None
                        rec.progress = {
                            **rec.progress,
                            "event": "completed",
                            "percent": 100,
                            "message": "Audiobook ready for download",
                        }
                    else:
                        rec.status = "failed"
                        rec.error = result.get("error", "Conversion failed")
                        rec.progress = {
                            **rec.progress,
                            "event": "error",
                            "message": rec.error,
                        }
        except SynthesisCancelledError:
            with self._lock:
                rec = self._jobs.get(job_id)
                if rec is not None:
                    now = time.time()
                    rec.status = "cancelled"
                    rec.updated_at = now
                    rec.finished_at = now
                    rec.progress = {
                        **rec.progress,
                        "event": "cancelled",
                        "message": "Generation cancelled",
                    }
        except Exception as exc:
            with self._lock:
                rec = self._jobs.get(job_id)
                if rec is not None:
                    now = time.time()
                    rec.status = "failed"
                    rec.error = str(exc)
                    rec.updated_at = now
                    rec.finished_at = now
                    rec.progress = {
                        **rec.progress,
                        "event": "error",
                        "message": str(exc),
                    }
        finally:
            with self._lock:
                if self._active_job_id == job_id:
                    self._active_job_id = None
            self._publish_snapshot(job_id, terminal=True)
