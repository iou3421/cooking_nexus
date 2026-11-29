"""Validate and re-encode private pantry photographs."""
from io import BytesIO
import warnings

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_STORED_BYTES = 256 * 1024
MAX_PIXELS = 12_000_000
MAX_DIMENSION = 512
MAX_CUSTOM_PHOTOS = 50

FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}


def normalize_photo(raw: bytes, content_type: str) -> bytes:
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Photo exceeds 2 MiB.")
    if content_type not in FORMATS:
        raise HTTPException(415, "Use a JPEG, PNG or WebP image.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw)) as image:
                if image.format != FORMATS[content_type]:
                    raise HTTPException(415, "Image format does not match Content-Type.")
                if image.width * image.height > MAX_PIXELS:
                    raise HTTPException(413, "Image exceeds 12 megapixels.")
                if getattr(image, "n_frames", 1) != 1:
                    raise HTTPException(422, "Animated images are not supported.")
                image.load()
                image = ImageOps.exif_transpose(image)
                image.thumbnail((MAX_DIMENSION, MAX_DIMENSION))
                # Fresh RGB image strips metadata and flattens transparency.
                rgba = image.convert("RGBA")
                clean = Image.new("RGB", rgba.size, "white")
                clean.paste(rgba, mask=rgba.getchannel("A"))
                for quality in (85, 70, 55, 40):
                    output = BytesIO()
                    clean.save(output, format="JPEG", quality=quality, optimize=True)
                    result = output.getvalue()
                    if len(result) <= MAX_STORED_BYTES:
                        return result
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(413, "Image dimensions are too large.") from None
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        raise HTTPException(422, "Invalid or damaged image.") from None
    raise HTTPException(413, "Photo could not be compressed within the storage limit.")
