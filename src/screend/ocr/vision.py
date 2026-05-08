"""OCR engine using macOS Vision framework (VNRecognizeTextRequest).

Uses pyobjc to access Apple's native Vision framework for high-quality,
on-device text recognition. Optimized for Apple Silicon.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from screend.logging_config import get_logger

logger = get_logger("ocr")


@dataclass
class TextRegion:
    """A recognized text region with position and confidence."""

    text: str
    confidence: float
    x: float = 0.0
    y: float = 0.0
    width: float = 0.0
    height: float = 0.0


@dataclass
class OCRResult:
    """Result of OCR processing on a single image."""

    text: str  # Full concatenated text
    confidence: float  # Average confidence across all regions
    regions: list[TextRegion] = field(default_factory=list)
    error: str | None = None

    @property
    def has_text(self) -> bool:
        return bool(self.text.strip())

    @property
    def word_count(self) -> int:
        return len(self.text.split()) if self.has_text else 0


def extract_text(image_path: Path) -> OCRResult:
    """Extract text from an image using macOS Vision framework.

    This uses Apple's VNRecognizeTextRequest which runs entirely on-device
    and is optimized for Apple Silicon. Typical processing time is ~200ms.

    Args:
        image_path: Path to the image file.

    Returns:
        OCRResult with extracted text, confidence scores, and region data.
    """
    try:
        import objc  # noqa: F401
        import Quartz
        import Vision
    except ImportError:
        logger.error(
            "pyobjc-framework-Vision not installed. "
            "Install with: pip install pyobjc-framework-Vision pyobjc-framework-Quartz"
        )
        return OCRResult(text="", confidence=0.0, error="pyobjc not installed")

    if not image_path.exists():
        return OCRResult(text="", confidence=0.0, error=f"File not found: {image_path}")

    try:
        # Load image via Core Graphics
        image_url = Quartz.CFURLCreateWithFileSystemPath(
            None, str(image_path), Quartz.kCFURLPOSIXPathStyle, False
        )
        image_source = Quartz.CGImageSourceCreateWithURL(image_url, None)
        if image_source is None:
            return OCRResult(text="", confidence=0.0, error="Failed to load image")

        cg_image = Quartz.CGImageSourceCreateImageAtIndex(image_source, 0, None)
        if cg_image is None:
            return OCRResult(text="", confidence=0.0, error="Failed to create CGImage")

        # Create Vision request handler
        handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(
            cg_image, {}
        )

        # Create text recognition request
        request = Vision.VNRecognizeTextRequest.alloc().init()
        request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
        request.setUsesLanguageCorrection_(True)

        # Perform the request
        success, error = handler.performRequests_error_([request], None)

        if not success or error:
            error_msg = str(error) if error else "Unknown Vision error"
            logger.error("Vision OCR failed: %s", error_msg)
            return OCRResult(text="", confidence=0.0, error=error_msg)

        # Process results
        results = request.results()
        if not results:
            logger.debug("No text found in image: %s", image_path.name)
            return OCRResult(text="", confidence=0.0)

        regions: list[TextRegion] = []
        texts: list[str] = []
        confidences: list[float] = []

        for observation in results:
            candidates = observation.topCandidates_(1)
            if not candidates:
                continue

            candidate = candidates[0]
            text = candidate.string()
            confidence = candidate.confidence()

            # Get bounding box (normalized coordinates)
            bbox = observation.boundingBox()

            region = TextRegion(
                text=text,
                confidence=confidence,
                x=bbox.origin.x,
                y=bbox.origin.y,
                width=bbox.size.width,
                height=bbox.size.height,
            )
            regions.append(region)
            texts.append(text)
            confidences.append(confidence)

        full_text = "\n".join(texts)
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0

        logger.info(
            "OCR completed: %d regions, %d words, avg confidence %.2f — %s",
            len(regions),
            len(full_text.split()),
            avg_confidence,
            image_path.name,
        )

        return OCRResult(text=full_text, confidence=avg_confidence, regions=regions)

    except Exception as e:
        logger.error("OCR failed for %s: %s", image_path.name, e, exc_info=True)
        return OCRResult(text="", confidence=0.0, error=str(e))


def get_image_dimensions(image_path: Path) -> tuple[int, int]:
    """Get image dimensions using macOS CGImageSource (no Pillow needed)."""
    try:
        import Quartz

        image_url = Quartz.CFURLCreateWithFileSystemPath(
            None, str(image_path), Quartz.kCFURLPOSIXPathStyle, False
        )
        source = Quartz.CGImageSourceCreateWithURL(image_url, None)
        if source is None:
            return (0, 0)

        props = Quartz.CGImageSourceCopyPropertiesAtIndex(source, 0, None)
        if props is None:
            return (0, 0)

        width = int(props.get(Quartz.kCGImagePropertyPixelWidth, 0))
        height = int(props.get(Quartz.kCGImagePropertyPixelHeight, 0))
        return (width, height)
    except Exception:
        return (0, 0)
