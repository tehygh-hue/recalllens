"""Image validation, downscaling and base64 encoding for vision calls."""

from __future__ import annotations

import base64
import hashlib
import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


class ImageValidationError(ValueError):
    """Raised when an uploaded file cannot be treated as a safe product photo."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class PreparedImage:
    jpeg_bytes: bytes
    data_url: str
    mime_type: str
    width: int
    height: int
    original_bytes: int
    sha256: str
    downscaled: bool

    def to_meta(self) -> dict:
        return {
            "mime_type": self.mime_type,
            "width": self.width,
            "height": self.height,
            "sent_bytes": len(self.jpeg_bytes),
            "original_bytes": self.original_bytes,
            "sha256": self.sha256,
            "downscaled": self.downscaled,
        }


def validate_and_prepare_image(
    data: bytes,
    *,
    content_type: str | None = None,
    max_bytes: int = 8 * 1024 * 1024,
    max_side: int = 1280,
) -> PreparedImage:
    """Validate an uploaded image and re-encode it as a small JPEG data URL."""
    if not data:
        raise ImageValidationError("empty_file", "The uploaded file is empty.")

    if len(data) > max_bytes:
        raise ImageValidationError(
            "image_too_large",
            f"Image is {len(data)} bytes; limit is {max_bytes} bytes.",
        )

    header = data[:16]
    sniffed = None
    if header.startswith(b"\xff\xd8\xff"):
        sniffed = "image/jpeg"
    elif header.startswith(b"\x89PNG\r\n\x1a\n"):
        sniffed = "image/png"
    elif header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        sniffed = "image/webp"

    if content_type:
        declared = content_type.split(";")[0].strip().lower()
        if declared not in ALLOWED_FORMATS.values() and declared != "application/octet-stream":
            raise ImageValidationError(
                "unsupported_type",
                f"Unsupported content type '{declared}'. Upload a JPEG, PNG or WebP photo.",
            )
        if sniffed and declared != sniffed and declared != "application/octet-stream":
            raise ImageValidationError(
                "type_mismatch",
                "The file content does not match its declared content type.",
            )

    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt = (probe.format or "").upper()
            probe.verify()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ImageValidationError("not_an_image", f"Could not read the image: {exc}") from exc

    if fmt not in ALLOWED_FORMATS:
        raise ImageValidationError(
            "unsupported_format",
            f"Unsupported image format '{fmt or 'unknown'}'. Use JPEG, PNG or WebP.",
        )

    try:
        with Image.open(io.BytesIO(data)) as img:
            img.load()
            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                background = Image.new("RGB", img.size, (255, 255, 255))
                rgba = img.convert("RGBA")
                background.paste(rgba, mask=rgba.split()[-1])
                img = background
            elif img.mode != "RGB":
                img = img.convert("RGB")

            width, height = img.size
            if max(width, height) < 32:
                raise ImageValidationError("image_too_small", "Image is too small to read a label.")

            downscaled = False
            if max(width, height) > max_side:
                img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
                downscaled = True
            width, height = img.size

            out = io.BytesIO()
            img.save(out, format="JPEG", quality=85, optimize=True)
    except ImageValidationError:
        raise
    except Exception as exc:  # pragma: no cover - defensive
        raise ImageValidationError("decode_failed", f"Could not decode the image: {exc}") from exc

    jpeg_bytes = out.getvalue()
    b64 = base64.b64encode(jpeg_bytes).decode("ascii")
    return PreparedImage(
        jpeg_bytes=jpeg_bytes,
        data_url=f"data:image/jpeg;base64,{b64}",
        mime_type=ALLOWED_FORMATS[fmt],
        width=width,
        height=height,
        original_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        downscaled=downscaled,
    )
