from io import BytesIO
from typing import BinaryIO

from PIL import Image, ImageOps

from config import MAX_IMAGE_BYTES, image_limit_label

MAX_PIXELS = 32_000_000
MAX_SIDE = 8192
MAX_JPEG_PIXELS = 120_000_000
MAX_JPEG_SIDE = 16_384
INFERENCE_SIDE = 1280
FORMATS = ("JPEG", "PNG", "WEBP")


class ImageValidationError(ValueError):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.status = status


def normalize_image(stream: BinaryIO, *, max_bytes=MAX_IMAGE_BYTES) -> bytes:
    raw = stream.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ImageValidationError("image_too_large", f"Choose an image up to {image_limit_label(max_bytes)}.", 413)

    try:
        with Image.open(BytesIO(raw), formats=FORMATS) as image:
            width, height = image.size
            jpeg = image.format == "JPEG"
            max_pixels = MAX_JPEG_PIXELS if jpeg else MAX_PIXELS
            max_side = MAX_JPEG_SIDE if jpeg else MAX_SIDE
            if max(width, height) > max_side or width * height > max_pixels:
                raise ImageValidationError(
                    "invalid_dimensions",
                    f"This {image.format} is {width:,} × {height:,} pixels. Export it at a lower resolution "
                    f"with up to {max_pixels // 1_000_000} MP and {max_side:,} pixels per side.",
                )
            if getattr(image, "is_animated", False):
                raise ImageValidationError("animated_image", "Choose a single still photo.")
            image.verify()

        with Image.open(BytesIO(raw), formats=FORMATS) as image:
            longest = max(image.size)
            if image.format == "JPEG" and longest > INFERENCE_SIDE:
                # Ask the JPEG decoder to scale before allocating the decoded image.
                target = tuple(max(1, side * INFERENCE_SIDE // longest) for side in image.size)
                image.draft(None, target)
            image.thumbnail((INFERENCE_SIDE, INFERENCE_SIDE), Image.Resampling.LANCZOS)
            ImageOps.exif_transpose(image, in_place=True)
            rgba = image.convert("RGBA")
            clean = Image.new("RGB", image.size, "white")
            clean.paste(rgba, mask=rgba.getchannel("A"))
            output = BytesIO()
            clean.save(output, "JPEG", quality=86, optimize=True)
            return output.getvalue()
    except Image.DecompressionBombError:
        raise ImageValidationError(
            "invalid_dimensions", "This photo's pixel dimensions are too large. Export it at a lower resolution."
        ) from None
    except (OSError, SyntaxError, ValueError, OverflowError) as exc:
        if isinstance(exc, ImageValidationError):
            raise
        raise ImageValidationError("invalid_image", "Choose a readable JPEG, PNG, or WebP photo.") from None
