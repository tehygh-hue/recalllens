"""Command line interface: `python -m recalllens.cli scan photo.jpg`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import Settings, VALID_REGIONS
from .image_utils import ImageValidationError
from .pipeline import ConfigurationError, PipelineError, run_scan
from .report import render_markdown, render_report_html
from .store import save_scan


def _guess_type(filename: str) -> str | None:
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    return {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
    }.get(suffix)


def cmd_scan(args: argparse.Namespace) -> int:
    settings = Settings.from_env()
    settings.data_dir = args.data_dir or settings.data_dir
    path = Path(args.image)
    if not path.exists():
        print(f"error: file not found: {path}", file=sys.stderr)
        return 2
    data = path.read_bytes()
    try:
        record = run_scan(
            data,
            content_type=_guess_type(path.name),
            filename=path.name,
            note=args.note or "",
            region=args.region,
            settings=settings,
        )
    except ConfigurationError as exc:
        print(f"configuration error: {exc.message}", file=sys.stderr)
        return 3
    except ImageValidationError as exc:
        print(f"image error: {exc.code}: {exc.message}", file=sys.stderr)
        return 2
    except PipelineError as exc:
        print(f"pipeline error: {exc.code}: {exc.message}", file=sys.stderr)
        return 4

    save_scan(record, settings.data_dir)

    if args.json:
        print(json.dumps(record, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(record))

    if args.html_out:
        Path(args.html_out).write_text(render_report_html(record), encoding="utf-8")
        print(f"\nHTML report written to {args.html_out}")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON record written to {args.json_out}")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("recalllens.app:app", host=args.host, port=args.port, reload=False)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="recalllens", description="Photo-to-cited product recall verdicts")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="scan one product photo")
    scan.add_argument("image", help="path to a JPEG/PNG/WebP photo")
    scan.add_argument("--note", default="", help="optional context (e.g. 'bought used')")
    scan.add_argument("--region", default="auto", choices=VALID_REGIONS, help="market hint")
    scan.add_argument("--json", action="store_true", help="print the full JSON record")
    scan.add_argument("--json-out", default="", help="write the JSON record to a file")
    scan.add_argument("--html-out", default="", help="write a standalone HTML report to a file")
    scan.add_argument("--data-dir", default="", help="override RECALLLENS_DATA_DIR")
    scan.set_defaults(func=cmd_scan)

    serve = sub.add_parser("serve", help="run the web app")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8080)
    serve.set_defaults(func=cmd_serve)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
