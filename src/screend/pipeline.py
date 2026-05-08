"""Main processing pipeline — orchestrates the full screenshot workflow."""

from __future__ import annotations

import hashlib
import queue
import threading
from datetime import datetime
from pathlib import Path

from screend.ai.analyzer import AnalysisResult, ScreenshotAnalyzer
from screend.config import AppConfig
from screend.database.repository import ScreenshotRepository
from screend.logging_config import get_logger
from screend.ocr.vision import get_image_dimensions
from screend.organizer.mover import get_target_directory, move_screenshot
from screend.organizer.renamer import generate_unique_filename, sanitize_filename

logger = get_logger("pipeline")


def compute_file_hash(path: Path) -> str:
    """Compute SHA-256 hash of a file."""
    sha256 = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


class ProcessingPipeline:
    """Processes screenshots from the queue through the full pipeline.

    Pipeline steps:
    1. Compute file hash → check for duplicates
    2. Run OCR + AI analysis
    3. Generate sanitized filename
    4. Determine target folder
    5. Move file (atomic)
    6. Insert into database
    """

    def __init__(
        self,
        config: AppConfig,
        repo: ScreenshotRepository,
        analyzer: ScreenshotAnalyzer,
    ) -> None:
        self._config = config
        self._repo = repo
        self._analyzer = analyzer
        self._workers: list[threading.Thread] = []
        self._running = False

    def process_single(self, image_path: Path) -> int | None:
        """Process a single screenshot through the full pipeline.

        Returns the database record ID on success, None on failure.
        """
        logger.info("🔄 Processing: [bold]%s[/bold]", image_path.name)

        if not image_path.exists():
            logger.error("File not found: %s", image_path)
            return None

        try:
            # Step 1: Duplicate check
            file_hash = compute_file_hash(image_path)
            existing = self._repo.get_by_hash(file_hash)
            if existing:
                logger.warning("Duplicate detected (hash match): %s → %s", image_path.name, existing.renamed_name)
                return existing.id

            # Step 2: Get image metadata (using CGImageSource, no Pillow)
            file_size = image_path.stat().st_size
            width, height = get_image_dimensions(image_path)
            try:
                created_at = datetime.fromtimestamp(image_path.stat().st_birthtime)
            except AttributeError:
                created_at = datetime.fromtimestamp(image_path.stat().st_mtime)

            # Step 3: Run AI analysis
            analysis = self._analyzer.analyze(image_path)

            # Step 4: Generate filename
            base_name = sanitize_filename(
                analysis.suggested_filename,
                max_length=self._config.max_filename_length,
            )
            target_dir = get_target_directory(
                self._config,
                category=analysis.category,
                project=analysis.project,
                created_at=created_at,
            )
            new_filename = generate_unique_filename(
                base_name, image_path.suffix.lower(), target_dir
            )

            # Step 5: Pre-move existence check (file can disappear during analysis)
            if not image_path.exists():
                logger.warning("File disappeared during processing: %s", image_path.name)
                return None

            # Step 6: Move file (atomic)
            new_path = move_screenshot(image_path, target_dir, new_filename)

            # Step 7: Insert into database
            record_id = self._repo.insert(
                original_name=image_path.name,
                renamed_name=new_filename,
                original_path=str(image_path),
                current_path=str(new_path),
                category=analysis.category,
                summary=analysis.summary,
                app=analysis.app,
                project=analysis.project,
                ocr_text=analysis.ocr_text,
                ocr_confidence=analysis.ocr_confidence,
                ai_raw_response=analysis.ai_raw_response,
                ai_used=analysis.ai_used,
                file_size=file_size,
                width=width,
                height=height,
                file_hash=file_hash,
                tags=analysis.tags,
                created_at=created_at,
            )

            logger.info(
                "✅ [bold green]Done:[/bold green] %s → [bold]%s[/bold] [dim](%s)[/dim]",
                image_path.name, new_filename, analysis.category,
            )
            return record_id

        except Exception as e:
            logger.error("❌ Pipeline failed for %s: %s", image_path.name, e, exc_info=True)
            return None

    def start_workers(self, processing_queue: queue.Queue[Path], num_workers: int = 1) -> None:
        """Start background worker threads to process the queue."""
        self._running = True
        for i in range(num_workers):
            t = threading.Thread(
                target=self._worker_loop,
                args=(processing_queue,),
                name=f"pipeline-worker-{i}",
                daemon=True,
            )
            t.start()
            self._workers.append(t)
        logger.info("Started %d pipeline worker(s)", num_workers)

    def _worker_loop(self, q: queue.Queue[Path]) -> None:
        """Worker thread that pulls items from the queue and processes them."""
        while self._running:
            try:
                path = q.get(timeout=1.0)
            except queue.Empty:
                continue

            try:
                self.process_single(path)
            except Exception as e:
                logger.error("Worker error: %s", e, exc_info=True)
            finally:
                q.task_done()

    def stop(self) -> None:
        """Signal workers to stop."""
        self._running = False
        for t in self._workers:
            t.join(timeout=5)
        self._workers.clear()
        logger.info("Pipeline workers stopped")
