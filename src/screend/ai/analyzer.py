"""Screenshot analysis orchestrator — combines OCR + AI for full analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from screend.ai.client import OllamaClient, OllamaError
from screend.ai.prompts import build_analysis_prompt
from screend.config import AppConfig
from screend.constants import CATEGORY_HINTS, DEFAULT_CATEGORY, VALID_CATEGORIES
from screend.logging_config import get_logger
from screend.ocr.vision import OCRResult, extract_text
from screend.organizer.renamer import sanitize_filename

logger = get_logger("ai.analyzer")


@dataclass
class AnalysisResult:
    """Complete analysis result for a screenshot."""
    summary: str = ""
    category: str = DEFAULT_CATEGORY
    tags: list[str] = field(default_factory=list)
    app: str = ""
    project: str | None = None
    suggested_filename: str = ""
    ocr_text: str = ""
    ocr_confidence: float = 0.0
    ai_raw_response: str = ""
    ai_used: bool = False
    error: str | None = None


def _detect_category_from_ocr(ocr_text: str) -> str:
    """Deterministically detect category from OCR text using keyword heuristics."""
    if not ocr_text.strip():
        return DEFAULT_CATEGORY

    text_lower = ocr_text.lower()
    scores: dict[str, int] = {}

    for category, keywords in CATEGORY_HINTS.items():
        score = sum(1 for kw in keywords if kw.lower() in text_lower)
        if score > 0:
            scores[category] = score

    if scores:
        return max(scores, key=scores.get)
    return DEFAULT_CATEGORY


def _derive_filename_from_ocr(ocr_text: str) -> str:
    """Generate a descriptive filename from OCR text alone."""
    if not ocr_text.strip():
        return "screenshot"

    # Take the most prominent words (skip very short ones)
    words = [w.strip(".,;:!?()[]{}\"'") for w in ocr_text.split()]
    words = [w for w in words if len(w) > 2 and w.isalpha()]

    if words:
        # Take up to 4 unique words
        seen: set[str] = set()
        unique: list[str] = []
        for w in words:
            w_lower = w.lower()
            if w_lower not in seen:
                seen.add(w_lower)
                unique.append(w_lower)
            if len(unique) >= 4:
                break
        return sanitize_filename("-".join(unique))

    return "screenshot"


class ScreenshotAnalyzer:
    """Orchestrates OCR + Ollama AI analysis of screenshots.

    Degrades gracefully when AI is unavailable:
    - AI enabled + available: Full analysis (OCR + Ollama)
    - AI enabled + unavailable: OCR-only with heuristic categorization
    - AI disabled: OCR-only with heuristic categorization
    """

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._client: OllamaClient | None = None

    @property
    def _ollama(self) -> OllamaClient:
        """Lazy Ollama client — only created on first use."""
        if self._client is None:
            self._client = OllamaClient(self._config.ollama)
        return self._client

    def analyze(self, image_path: Path) -> AnalysisResult:
        """Run full analysis pipeline on a screenshot.

        1. OCR (Vision framework) — always runs first (~200ms)
        2. AI analysis (Ollama) — if enabled and available
        3. Heuristic fallback — if AI unavailable
        """
        logger.info("Analyzing: %s", image_path.name)

        # Step 1: Run OCR (always)
        ocr_result = self._run_ocr(image_path)

        # Step 2: AI or heuristic analysis
        if self._config.ai.enabled:
            result = self._run_ai_analysis(image_path, ocr_result)
        else:
            result = self._build_ocr_only_result(ocr_result)

        logger.info(
            "Analysis complete: category=%s, filename=%s, ai=%s — %s",
            result.category, result.suggested_filename, result.ai_used, image_path.name,
        )
        return result

    def _run_ocr(self, image_path: Path) -> OCRResult:
        """Run OCR with error handling."""
        try:
            return extract_text(image_path)
        except Exception as e:
            logger.error("OCR failed: %s", e)
            return OCRResult(text="", confidence=0.0, error=str(e))

    def _build_ocr_only_result(self, ocr_result: OCRResult) -> AnalysisResult:
        """Build analysis result using only OCR text + heuristics."""
        category = _detect_category_from_ocr(ocr_result.text)
        filename = _derive_filename_from_ocr(ocr_result.text)

        return AnalysisResult(
            ocr_text=ocr_result.text,
            ocr_confidence=ocr_result.confidence,
            summary=f"Screenshot with {ocr_result.word_count} words of text",
            category=category,
            suggested_filename=filename,
            ai_used=False,
        )

    def _run_ai_analysis(self, image_path: Path, ocr_result: OCRResult) -> AnalysisResult:
        """Send screenshot to Ollama for semantic analysis, falling back to OCR-only."""
        if not self._ollama.is_available():
            logger.warning("Ollama not available — using OCR-only fallback")
            result = self._build_ocr_only_result(ocr_result)
            result.error = "Ollama not available"
            return result

        result = AnalysisResult(
            ocr_text=ocr_result.text,
            ocr_confidence=ocr_result.confidence,
        )

        try:
            prompt = build_analysis_prompt(ocr_result.text)
            response = self._ollama.chat(
                messages=[{"role": "user", "content": prompt}],
                images=[image_path],
                format_json=True,
            )
            result.ai_raw_response = response.content
            result.ai_used = True

            data = response.as_json()
            if data is None:
                logger.warning("AI returned non-JSON response")
                result.error = "Invalid JSON from AI"
                result.suggested_filename = _derive_filename_from_ocr(ocr_result.text)
                result.category = _detect_category_from_ocr(ocr_result.text)
                return result

            # Populate result from AI response
            result.summary = str(data.get("summary", ""))[:500]
            result.app = str(data.get("app", ""))[:100]
            result.suggested_filename = str(data.get("filename", "screenshot"))[:100]

            # Validate category
            raw_category = str(data.get("category", DEFAULT_CATEGORY)).lower().strip()
            result.category = raw_category if raw_category in VALID_CATEGORIES else DEFAULT_CATEGORY

            # Process tags
            raw_tags = data.get("tags", [])
            if isinstance(raw_tags, list):
                result.tags = [str(t).lower().strip() for t in raw_tags[:10] if t]

            # Project (nullable)
            raw_project = data.get("project")
            if raw_project and str(raw_project).lower() not in ("null", "none", ""):
                result.project = str(raw_project)[:100]

        except OllamaError as e:
            logger.error("AI analysis failed: %s", e)
            result = self._build_ocr_only_result(ocr_result)
            result.error = str(e)
        except Exception as e:
            logger.error("Unexpected error in AI analysis: %s", e, exc_info=True)
            result = self._build_ocr_only_result(ocr_result)
            result.error = str(e)

        return result

    def is_ready(self) -> tuple[bool, str]:
        """Check if the analyzer is ready (Ollama available + model loaded)."""
        if not self._config.ai.enabled:
            return True, "AI disabled (OCR-only mode)"
        if not self._ollama.is_available():
            return False, "Ollama is not running"
        if not self._ollama.has_model():
            return False, f"Model '{self._config.ollama.model}' not found"
        return True, "Ready"

    def close(self) -> None:
        """Clean up resources."""
        if self._client is not None:
            self._client.close()
            self._client = None
