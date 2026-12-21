"""FastAPI web app for RecallLens (upload -> verdict -> shareable report)."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import __version__
from .config import Settings
from .image_utils import ImageValidationError
from .pipeline import ConfigurationError, PipelineError, run_scan
from .report import render_markdown, render_report_html, verdict_meta
from .store import get_scan, image_path, list_scans, save_scan

PKG_DIR = Path(__file__).parent
STATIC_DIR = PKG_DIR / "static"
TEMPLATE_DIR = PKG_DIR / "templates"


def create_app(settings: Settings | None = None, *, nebius=None, tavily=None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(title="RecallLens", version=__version__, docs_url="/api/docs", redoc_url=None)
    templates = Jinja2Templates(directory=str(TEMPLATE_DIR))
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    def _nebius_configured() -> bool:
        return bool(nebius is not None or settings.nebius_api_key)

    def _tavily_configured() -> bool:
        return bool(tavily is not None or settings.tavily_api_key)

    @app.get("/healthz")
    def healthz() -> dict:
        return {
            "ok": True,
            "version": __version__,
            "nebius_configured": _nebius_configured(),
            "tavily_configured": _tavily_configured(),
            "nebius_base_url": settings.nebius_base_url,
            "vision_model": settings.vision_model,
            "verify_model": settings.verify_model,
        }

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "settings": settings,
                "nebius_ok": _nebius_configured(),
                "tavily_ok": _tavily_configured(),
                "verdict_meta": verdict_meta,
            },
        )

    @app.post("/api/scan")
    def api_scan(
        image: UploadFile = File(...),
        note: str = Form(""),
        region: str = Form("auto"),
    ):
        try:
            data = image.file.read(settings.max_image_bytes + 1)
        except Exception as exc:  # pragma: no cover
            raise HTTPException(status_code=400, detail={"code": "read_failed", "message": str(exc)})

        try:
            record = run_scan(
                data,
                content_type=image.content_type,
                filename=image.filename or "upload",
                note=note or "",
                region=(region or "auto").strip(),
                settings=settings,
                nebius=nebius,
                tavily=tavily,
            )
        except ImageValidationError as exc:
            raise HTTPException(status_code=400, detail={"code": exc.code, "message": exc.message})
        except ConfigurationError as exc:
            raise HTTPException(status_code=503, detail={"code": exc.code, "message": exc.message})
        except PipelineError as exc:
            raise HTTPException(status_code=502, detail={"code": exc.code, "message": exc.message})

        save_scan(record, settings.data_dir)
        record_with_url = dict(record)
        record_with_url["report_url"] = f"/scan/{record['id']}"
        return JSONResponse(record_with_url)

    @app.get("/api/scans")
    def api_scans(limit: int = 20) -> dict:
        limit = max(1, min(int(limit), 100))
        return {"scans": list_scans(settings.data_dir, limit=limit)}

    @app.get("/api/scans/{scan_id}")
    def api_scan_record(scan_id: str):
        record = get_scan(scan_id, settings.data_dir)
        if record is None:
            raise HTTPException(status_code=404, detail="scan_not_found")
        return JSONResponse(record)

    @app.get("/api/scans/{scan_id}/image")
    def api_scan_image(scan_id: str):
        path = image_path(settings.data_dir, scan_id)
        if path is None:
            raise HTTPException(status_code=404, detail="image_not_found")
        return FileResponse(str(path), media_type="image/jpeg")

    @app.get("/scan/{scan_id}", response_class=HTMLResponse)
    def scan_report(scan_id: str):
        record = get_scan(scan_id, settings.data_dir)
        if record is None:
            raise HTTPException(status_code=404, detail="scan_not_found")
        return HTMLResponse(render_report_html(record))

    @app.get("/scan/{scan_id}/report.json")
    def scan_report_json(scan_id: str):
        record = get_scan(scan_id, settings.data_dir)
        if record is None:
            raise HTTPException(status_code=404, detail="scan_not_found")
        return JSONResponse(record)

    @app.get("/scan/{scan_id}/report.md")
    def scan_report_md(scan_id: str):
        record = get_scan(scan_id, settings.data_dir)
        if record is None:
            raise HTTPException(status_code=404, detail="scan_not_found")
        return PlainTextResponse(render_markdown(record), media_type="text/markdown; charset=utf-8")

    return app


app = create_app()
