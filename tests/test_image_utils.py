"""Image validation and normalisation tests."""

from __future__ import annotations

import base64
import io

import pytest
from PIL import Image

from conftest import make_png
from recalllens.image_utils import ImageValidationError, validate_and_prepare_image


def test_png_is_reencoded_as_jpeg_data_url():
    png = make_png(640, 480)
    prepared = validate_and_prepare_image(png, content_type="image/png", max_bytes=5_000_000, max_side=1280)

    assert prepared.mime_type == "image/png"
    assert prepared.data_url.startswith("data:image/jpeg;base64,")
    decoded = base64.b64decode(prepared.data_url.split(",", 1)[1])
    assert decoded[:3] == b"\xff\xd8\xff"
    assert prepared.width == 640 and prepared.height == 480
    assert prepared.downscaled is False
    assert len(prepared.sha256) == 64
    assert prepared.original_bytes == len(png)


def test_large_image_is_downscaled_to_max_side():
    png = make_png(3200, 2400)
    prepared = validate_and_prepare_image(png, content_type="image/png", max_bytes=20_000_000, max_side=800)
    assert prepared.downscaled is True
    assert max(prepared.width, prepared.height) == 800
    assert prepared.width == 800 and prepared.height == 600
    assert len(prepared.jpeg_bytes) < len(png)


def test_transparent_png_is_flattened_onto_white():
    img = Image.new("RGBA", (120, 80), (255, 0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    prepared = validate_and_prepare_image(buf.getvalue(), content_type="image/png")
    with Image.open(io.BytesIO(prepared.jpeg_bytes)) as out:
        assert out.mode == "RGB"
        corner = out.getpixel((5, 5))
        assert all(channel > 230 for channel in corner)


@pytest.mark.parametrize(
    "data,content_type,code",
    [
        (b"", "image/png", "empty_file"),
        (b"hello world not an image", "image/png", "not_an_image"),
        (b"hello", "text/plain", "unsupported_type"),
        (b"\x89PNG\r\n\x1a\n" + b"0" * 40, "image/jpeg", "type_mismatch"),
    ],
)
def test_invalid_inputs_are_rejected(data, content_type, code):
    with pytest.raises(ImageValidationError) as info:
        validate_and_prepare_image(data, content_type=content_type)
    assert info.value.code == code


def test_size_limit_and_minimum_dimensions():
    png = make_png(640, 480)
    with pytest.raises(ImageValidationError) as info:
        validate_and_prepare_image(png, content_type="image/png", max_bytes=100)
    assert info.value.code == "image_too_large"

    tiny = make_png(16, 16)
    with pytest.raises(ImageValidationError) as info:
        validate_and_prepare_image(tiny, content_type="image/png")
    assert info.value.code == "image_too_small"


def test_unsupported_format_is_rejected():
    img = Image.new("RGB", (64, 64), (10, 20, 30))
    buf = io.BytesIO()
    img.save(buf, format="GIF")
    with pytest.raises(ImageValidationError) as info:
        validate_and_prepare_image(buf.getvalue(), content_type="application/octet-stream")
    assert info.value.code == "unsupported_format"
