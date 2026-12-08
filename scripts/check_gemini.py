import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import settings
from services.gemini import GeminiAnalyzer, GeminiError
from services.image_validator import ImageValidationError, normalize_image


def main():
    parser = argparse.ArgumentParser(description="Validate a live Gemini response to a household item photo.")
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    config = settings()
    analyzer = GeminiAnalyzer(
        config["GEMINI_API_KEY"], config["GEMINI_MODEL"], config["GEMINI_TIMEOUT_MS"]
    )
    try:
        with args.image.open("rb") as image:
            result = analyzer.analyze(normalize_image(image))
    except (ImageValidationError, GeminiError) as exc:
        print(f"{exc.code} (HTTP {exc.status}) — {exc}", file=sys.stderr)
        return 1
    except OSError:
        print("Could not open the input image.", file=sys.stderr)
        return 1
    print(f"Live Gemini model: {result.model}")
    print(f"Measured latency: {result.latency_ms} ms")
    print(f"Validated identification: {result.analysis.item_name!r} ({result.analysis.category})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
