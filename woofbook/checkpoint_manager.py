import json
import os
import re
import time
from pathlib import Path
from typing import Optional

_WINDOWS_DRIVE_PREFIX_PATTERN = re.compile(r"^[A-Za-z]:[\\/]")


class CheckpointManager:
    def __init__(self, book_output_directory: Path):
        self.book_output_directory = Path(book_output_directory).resolve()
        self.book_output_directory.mkdir(parents=True, exist_ok=True)
        self.checkpoint_file_path = self.book_output_directory / ".checkpoint.json"
        self.checkpoint_data = self._load_checkpoint_data()

    def _load_checkpoint_data(self) -> dict:
        if self.checkpoint_file_path.exists():
            try:
                with open(self.checkpoint_file_path, "r", encoding="utf-8") as checkpoint_file:
                    return json.load(checkpoint_file)
            except Exception:
                return {"completed_chapters": {}}
        return {"completed_chapters": {}}

    def _save_checkpoint_data(self) -> None:
        with open(self.checkpoint_file_path, "w", encoding="utf-8") as checkpoint_file:
            json.dump(self.checkpoint_data, checkpoint_file, indent=2)

    def _serialize_chapter_path(self, audio_file_path: Path) -> str:
        """Store audio path relative to book_output_directory as POSIX when possible."""
        resolved_audio = Path(audio_file_path).resolve()
        try:
            return resolved_audio.relative_to(self.book_output_directory).as_posix()
        except ValueError:
            try:
                return Path(os.path.relpath(resolved_audio, self.book_output_directory)).as_posix()
            except ValueError:
                return resolved_audio.as_posix()

    def _resolve_chapter_path(self, stored_path_str: str) -> Path:
        """Resolve relative or legacy absolute checkpoint paths back to an existing local Path."""
        normalized = stored_path_str.replace("\\", "/")
        is_explicit_absolute = (
            Path(stored_path_str).is_absolute()
            or normalized.startswith("/")
            or bool(_WINDOWS_DRIVE_PREFIX_PATTERN.match(stored_path_str))
        )
        if not is_explicit_absolute:
            return (self.book_output_directory / normalized).resolve()

        native_candidate = Path(stored_path_str)
        if native_candidate.is_absolute() and native_candidate.exists():
            return native_candidate.resolve()

        # Backward-compatible fallback when a folder with legacy absolute paths was moved across hosts/dirs.
        filename_only = Path(normalized).name
        if filename_only:
            local_candidate = (self.book_output_directory / filename_only).resolve()
            if local_candidate.exists():
                return local_candidate

        return native_candidate

    def is_chapter_completed(self, chapter_index: int) -> bool:
        chapter_key = str(chapter_index)
        completed_chapters = self.checkpoint_data.get("completed_chapters", {})
        if chapter_key in completed_chapters:
            audio_file_path = self._resolve_chapter_path(
                completed_chapters[chapter_key]["file_path"]
            )
            if audio_file_path.exists() and audio_file_path.stat().st_size > 0:
                return True
        return False

    def get_completed_chapter_file_path(self, chapter_index: int) -> Optional[Path]:
        chapter_key = str(chapter_index)
        if self.is_chapter_completed(chapter_index):
            return self._resolve_chapter_path(
                self.checkpoint_data["completed_chapters"][chapter_key]["file_path"]
            )
        return None

    def record_chapter_completion(
        self,
        chapter_index: int,
        audio_file_path: Path,
        chapter_title: str,
    ) -> None:
        if "completed_chapters" not in self.checkpoint_data:
            self.checkpoint_data["completed_chapters"] = {}

        self.checkpoint_data["completed_chapters"][str(chapter_index)] = {
            "title": chapter_title,
            "file_path": self._serialize_chapter_path(audio_file_path),
            "timestamp": time.time(),
        }
        self._save_checkpoint_data()

    def clear_checkpoints(self) -> None:
        if self.checkpoint_file_path.exists():
            self.checkpoint_file_path.unlink()
        self.checkpoint_data = {"completed_chapters": {}}

    get_completed_file = get_completed_chapter_file_path
    record_chapter = record_chapter_completion
    clear = clear_checkpoints
