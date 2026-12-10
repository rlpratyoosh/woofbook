import asyncio
import importlib.resources
import json
import mimetypes
import queue
import secrets
import shutil
import sys
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Dict, Iterable, Optional, Tuple

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from pydantic import BaseModel

from woofbook.config import (
    DEFAULT_AUDIO_BITRATE,
    DEFAULT_CHAPTER_PAUSE_SECONDS,
    DEFAULT_OUTPUT_FORMAT,
    DEFAULT_PARAGRAPH_PAUSE_SECONDS,
    DEFAULT_VOICE,
)
from woofbook.pdf_extractor import PDFExtractor

from .manager import (
    TERMINAL_JOB_STATUSES,
    JobConflictError,
    JobManager,
    JobNotFoundError,
    ModelBusyError,
    ModelManager,
)

SESSION_COOKIE_NAME = "woofbook_session"
AUTH_HEADER_NAME = "X-Woofbook-Token"
DEFAULT_MAX_UPLOAD_BYTES = 200 * 1024 * 1024
_UPLOAD_CHUNK_BYTES = 64 * 1024


class LoadModelRequest(BaseModel):
    voice: str = DEFAULT_VOICE
    weights_path: Optional[str] = None


_STATIC_MEDIA_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


def _read_static_asset_bytes(relative_asset: str) -> Optional[bytes]:
    """Read a static asset safely from _MEIPASS, importlib.resources, or local static/."""
    normalized = relative_asset.replace("\\", "/").lstrip("/")
    if not normalized:
        return None

    pure_path = PurePosixPath(normalized)
    if pure_path.is_absolute() or ".." in pure_path.parts or "\x00" in normalized:
        return None

    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        meipass_dir = Path(meipass)
        for base in (
            meipass_dir / "woofbook" / "web" / "static",
            meipass_dir / "web" / "static",
            meipass_dir / "static",
        ):
            base_resolved = base.resolve()
            candidate = (base_resolved / Path(*pure_path.parts)).resolve()
            if candidate.is_file() and candidate.is_relative_to(base_resolved):
                return candidate.read_bytes()

    try:
        resource = importlib.resources.files("woofbook.web").joinpath("static", *pure_path.parts)
        if resource.is_file():
            return resource.read_bytes()
    except Exception:
        pass

    local_base = (Path(__file__).resolve().parent / "static").resolve()
    local_candidate = (local_base / Path(*pure_path.parts)).resolve()
    if local_candidate.is_file() and local_candidate.is_relative_to(local_base):
        return local_candidate.read_bytes()

    return None


def _media_type_for_asset(asset_path: str) -> str:
    suffix = PurePosixPath(asset_path).suffix.lower()
    if suffix in _STATIC_MEDIA_TYPES:
        return _STATIC_MEDIA_TYPES[suffix]
    guessed, _ = mimetypes.guess_type(asset_path)
    return guessed or "application/octet-stream"


def load_index_html() -> str:
    """Load single-page UI HTML from _MEIPASS, importlib.resources, or repo path."""
    raw = _read_static_asset_bytes("index.html")
    if raw is not None:
        return raw.decode("utf-8")
    raise FileNotFoundError("Could not locate woofbook/web/static/index.html")


def _parse_bool(value: Any, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _validate_local_pdf_path(raw_path: str) -> Path:
    candidate = Path(raw_path.strip()).expanduser()
    if not candidate.exists() or not candidate.is_file():
        raise HTTPException(status_code=400, detail=f"PDF file not found: {candidate}")
    if candidate.suffix.lower() != ".pdf":
        raise HTTPException(status_code=400, detail="Local path must point to a .pdf file.")
    return candidate.resolve()


async def _stream_uploaded_pdf(
    uploaded: UploadFile,
    destination: Path,
    max_upload_bytes: int,
) -> Path:
    filename = uploaded.filename or ""
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Uploaded file must have a .pdf extension.")

    total_written = 0
    first_chunk_checked = False
    try:
        with open(destination, "wb") as out_file:
            while True:
                chunk = await uploaded.read(_UPLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                if not first_chunk_checked:
                    first_chunk_checked = True
                    if not chunk.startswith(b"%PDF-"):
                        raise HTTPException(
                            status_code=400,
                            detail="Uploaded file does not have a valid %PDF- header.",
                        )
                total_written += len(chunk)
                if total_written > max_upload_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Uploaded PDF exceeds maximum size limit of {max_upload_bytes} bytes.",
                    )
                out_file.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise

    if total_written == 0:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")

    return destination


async def _extract_request_fields(request: Request) -> Tuple[Optional[UploadFile], Dict[str, Any]]:
    content_type = request.headers.get("content-type", "").lower()
    if "application/json" in content_type:
        try:
            data = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}") from exc
        if not isinstance(data, dict):
            raise HTTPException(status_code=400, detail="JSON body must be an object.")
        return None, data

    form = await request.form()
    uploaded = form.get("file")
    upload_obj = uploaded if isinstance(uploaded, UploadFile) or hasattr(uploaded, "read") else None
    fields: Dict[str, Any] = {}
    for key, value in form.items():
        if key == "file":
            continue
        fields[key] = value
    return upload_obj, fields


def create_app(
    *,
    auth_token: Optional[str] = None,
    allowed_hosts: Optional[Iterable[str]] = None,
    jobs_root: Optional[Path] = None,
    model_manager: Optional[ModelManager] = None,
    job_manager: Optional[JobManager] = None,
    shutdown_callback: Optional[Callable[[], None]] = None,
    on_startup: Optional[Callable[[], None]] = None,
    max_upload_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
) -> FastAPI:
    launch_token = auth_token or secrets.token_urlsafe(24)
    normalized_allowed_hosts = {
        h.strip().lower()
        for h in (allowed_hosts or ("127.0.0.1:8000", "localhost:8000"))
    }
    valid_sessions: set[str] = set()
    sessions_lock = asyncio.Lock()

    resolved_model_manager = model_manager or ModelManager()
    resolved_job_manager = job_manager or JobManager(
        model_manager=resolved_model_manager,
        jobs_root=jobs_root,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if on_startup is not None:
            on_startup()
        try:
            yield
        finally:
            resolved_job_manager.shutdown()

    app = FastAPI(title="Woofbook Local Web UI", lifespan=lifespan)
    app.state.auth_token = launch_token
    app.state.allowed_hosts = normalized_allowed_hosts
    app.state.valid_sessions = valid_sessions
    app.state.model_manager = resolved_model_manager
    app.state.job_manager = resolved_job_manager
    app.state.shutdown_callback = shutdown_callback

    @app.middleware("http")
    async def security_middleware(request: Request, call_next):
        host_header = request.headers.get("host", "").strip().lower()
        if host_header not in app.state.allowed_hosts:
            return JSONResponse(
                status_code=403,
                content={"detail": f"Forbidden Host header: {host_header!r}"},
            )

        if request.url.path.startswith("/api/"):
            header_token = request.headers.get(AUTH_HEADER_NAME, "")
            session_cookie = request.cookies.get(SESSION_COOKIE_NAME, "")
            header_ok = bool(header_token) and secrets.compare_digest(
                header_token, app.state.auth_token
            )
            cookie_ok = False
            if session_cookie:
                async with sessions_lock:
                    cookie_ok = any(
                        secrets.compare_digest(session_cookie, existing)
                        for existing in app.state.valid_sessions
                    )
            if not (header_ok or cookie_ok):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Unauthorized. Open the /auth URL printed in the terminal."},
                )

        return await call_next(request)

    @app.get("/auth")
    async def authenticate(token: str = ""):
        if not token or not secrets.compare_digest(token, app.state.auth_token):
            raise HTTPException(status_code=401, detail="Invalid launch token.")

        session_id = secrets.token_urlsafe(32)
        async with sessions_lock:
            app.state.valid_sessions.add(session_id)

        response = RedirectResponse(url="/", status_code=302)
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=session_id,
            httponly=True,
            samesite="strict",
            path="/",
        )
        return response

    @app.get("/", response_class=HTMLResponse)
    async def index():
        return HTMLResponse(content=load_index_html(), status_code=200)

    @app.get("/static/{asset_path:path}")
    async def serve_static_asset(asset_path: str):
        raw_bytes = _read_static_asset_bytes(asset_path)
        if raw_bytes is None:
            raise HTTPException(status_code=404, detail="Static asset not found.")
        return Response(
            content=raw_bytes,
            media_type=_media_type_for_asset(asset_path),
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/api/model/status")
    async def get_model_status():
        return resolved_model_manager.status()

    @app.post("/api/model/load")
    async def load_model(body: Optional[LoadModelRequest] = None):
        payload = body or LoadModelRequest()
        try:
            return await asyncio.to_thread(
                resolved_model_manager.load,
                voice=payload.voice,
                weights_path=payload.weights_path,
            )
        except ModelBusyError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.post("/api/model/unload")
    async def unload_model():
        try:
            return resolved_model_manager.unload()
        except ModelBusyError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/pdf/inspect")
    async def inspect_pdf(request: Request):
        uploaded, fields = await _extract_request_fields(request)
        has_upload = uploaded is not None and bool(getattr(uploaded, "filename", ""))
        raw_path = fields.get("pdf_path")
        has_path = raw_path is not None and bool(str(raw_path).strip())

        if has_upload == has_path:
            raise HTTPException(
                status_code=400,
                detail="Provide either an uploaded PDF file or pdf_path, not both or neither.",
            )

        temp_dir_ctx = None
        try:
            if has_upload:
                assert uploaded is not None
                temp_dir_ctx = tempfile.TemporaryDirectory()
                temp_pdf = Path(temp_dir_ctx.name) / "inspect.pdf"
                target_pdf = await _stream_uploaded_pdf(uploaded, temp_pdf, max_upload_bytes)
            else:
                target_pdf = _validate_local_pdf_path(str(raw_path))

            def _run_inspect() -> Dict[str, Any]:
                extractor = PDFExtractor(target_pdf)
                metadata = extractor.get_metadata()
                chapters = extractor.extract_chapters()
                return {
                    **metadata,
                    "chapters": [
                        {
                            "index": ch.index,
                            "title": ch.title,
                            "start_page": ch.start_page,
                            "end_page": ch.end_page,
                            "total_words": ch.total_words,
                        }
                        for ch in chapters
                    ],
                }

            return await asyncio.to_thread(_run_inspect)
        finally:
            if temp_dir_ctx is not None:
                temp_dir_ctx.cleanup()

    @app.post("/api/jobs", status_code=202)
    async def create_job(request: Request):
        uploaded, fields = await _extract_request_fields(request)
        has_upload = uploaded is not None and bool(getattr(uploaded, "filename", ""))
        raw_path = fields.get("pdf_path")
        has_path = raw_path is not None and bool(str(raw_path).strip())

        if has_upload == has_path:
            raise HTTPException(
                status_code=400,
                detail="Provide either an uploaded PDF file or pdf_path, not both or neither.",
            )

        job_id, workspace_dir = resolved_job_manager.allocate_job_workspace()
        try:
            if has_upload:
                assert uploaded is not None
                dest_pdf = workspace_dir / "input.pdf"
                pdf_path = await _stream_uploaded_pdf(uploaded, dest_pdf, max_upload_bytes)
                pdf_source = "upload"
                pdf_filename = Path(uploaded.filename or "input.pdf").name
            else:
                pdf_path = _validate_local_pdf_path(str(raw_path))
                pdf_source = "path"
                pdf_filename = pdf_path.name

            voice = str(fields.get("voice") or DEFAULT_VOICE)
            audio_format = str(fields.get("audio_format") or DEFAULT_OUTPUT_FORMAT)
            audio_bitrate = str(fields.get("audio_bitrate") or DEFAULT_AUDIO_BITRATE)
            paragraph_pause = float(
                fields.get("paragraph_pause_seconds")
                if fields.get("paragraph_pause_seconds") not in (None, "")
                else DEFAULT_PARAGRAPH_PAUSE_SECONDS
            )
            chapter_pause = float(
                fields.get("chapter_pause_seconds")
                if fields.get("chapter_pause_seconds") not in (None, "")
                else DEFAULT_CHAPTER_PAUSE_SECONDS
            )
            merge_master = _parse_bool(fields.get("merge_master"), default=True)
            raw_weights = fields.get("weights_path")
            weights_path = (
                Path(str(raw_weights)).expanduser().resolve() if raw_weights else None
            )

            record = resolved_job_manager.submit_job(
                job_id=job_id,
                workspace_dir=workspace_dir,
                pdf_path=pdf_path,
                pdf_source=pdf_source,
                pdf_filename=pdf_filename,
                voice=voice,
                audio_format=audio_format,
                audio_bitrate=audio_bitrate,
                paragraph_pause_seconds=paragraph_pause,
                chapter_pause_seconds=chapter_pause,
                merge_master=merge_master,
                weights_path=weights_path,
            )
            return {"job_id": record.job_id, "status": record.status}
        except HTTPException:
            shutil.rmtree(workspace_dir, ignore_errors=True)
            raise
        except ValueError as exc:
            shutil.rmtree(workspace_dir, ignore_errors=True)
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception:
            shutil.rmtree(workspace_dir, ignore_errors=True)
            raise

    @app.get("/api/jobs/{job_id}")
    async def get_job_status(job_id: str):
        try:
            return resolved_job_manager.get_job(job_id)
        except JobNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/jobs/{job_id}/events")
    async def stream_job_events(job_id: str, request: Request):
        try:
            initial_snapshot, sub_queue = resolved_job_manager.subscribe(job_id)
        except JobNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        async def event_generator():
            try:
                yield f"data: {json.dumps(initial_snapshot)}\n\n"
                if initial_snapshot["status"] in TERMINAL_JOB_STATUSES:
                    return

                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        item = await asyncio.to_thread(sub_queue.get, True, 0.5)
                    except queue.Empty:
                        yield ": keepalive\n\n"
                        continue

                    if item is None:
                        break
                    yield f"data: {json.dumps(item)}\n\n"
                    if item.get("status") in TERMINAL_JOB_STATUSES:
                        break
            finally:
                resolved_job_manager.unsubscribe(job_id, sub_queue)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    @app.post("/api/jobs/{job_id}/cancel")
    async def cancel_job(job_id: str):
        try:
            return resolved_job_manager.cancel_job(job_id)
        except JobNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/jobs/{job_id}/download")
    async def download_job_output(job_id: str, bundle: Optional[str] = None):
        bundle_zip = (bundle or "").strip().lower() == "zip"
        try:
            artifact_path, filename, media_type = resolved_job_manager.get_download_artifact(
                job_id, bundle_zip=bundle_zip
            )
        except JobNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except JobConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        return FileResponse(
            path=artifact_path,
            filename=filename,
            media_type=media_type,
        )

    @app.delete("/api/jobs/{job_id}")
    async def delete_job(job_id: str):
        try:
            resolved_job_manager.delete_job(job_id)
            return {"deleted": job_id}
        except JobNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except JobConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/shutdown")
    async def shutdown_server():
        resolved_job_manager.cancel_all()
        cb = app.state.shutdown_callback
        if cb is not None:
            cb()
        return {"status": "shutting_down"}

    return app
