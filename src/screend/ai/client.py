"""Ollama HTTP client with retries, timeouts, and structured JSON output.

Provides a robust abstraction over the Ollama REST API at localhost:11434.
Supports multimodal models (Gemma 4) with base64-encoded image input.
"""

from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from screend.config import OllamaConfig
from screend.logging_config import get_logger

logger = get_logger("ai.client")


@dataclass
class OllamaResponse:
    """Parsed response from Ollama API."""

    content: str
    model: str
    total_duration_ms: float = 0.0
    eval_count: int = 0
    raw: dict[str, Any] | None = None

    def as_json(self) -> dict[str, Any] | None:
        """Parse content as JSON. Returns None if invalid."""
        try:
            # Handle markdown-wrapped JSON (```json ... ```)
            text = self.content.strip()
            if text.startswith("```"):
                lines = text.split("\n")
                # Remove first and last lines (```json and ```)
                lines = [l for l in lines if not l.strip().startswith("```")]
                text = "\n".join(lines).strip()
            return json.loads(text)
        except (json.JSONDecodeError, ValueError) as e:
            logger.warning("Failed to parse Ollama response as JSON: %s", e)
            logger.debug("Raw content: %s", self.content[:500])
            return None


class OllamaClient:
    """HTTP client for the Ollama API with retry logic and image support.

    Usage:
        client = OllamaClient(config)
        if client.is_available():
            response = client.chat(
                messages=[{"role": "user", "content": "Describe this image"}],
                images=[Path("screenshot.png")],
            )
            data = response.as_json()
    """

    def __init__(self, config: OllamaConfig) -> None:
        self._config = config
        self._base_url = config.base_url.rstrip("/")
        self._client: httpx.Client | None = None

    @property
    def _http(self) -> httpx.Client:
        """Lazy HTTP client — only connect on first use."""
        if self._client is None:
            self._client = httpx.Client(
                base_url=self._base_url,
                timeout=httpx.Timeout(
                    connect=5.0,
                    read=float(self._config.timeout),
                    write=10.0,
                    pool=5.0,
                ),
            )
        return self._client

    def is_available(self) -> bool:
        """Check if Ollama is running and responsive."""
        try:
            response = self._http.get("/api/tags", timeout=3.0)
            return response.status_code == 200
        except (httpx.ConnectError, httpx.TimeoutException):
            return False

    def list_models(self) -> list[str]:
        """List available models."""
        try:
            response = self._http.get("/api/tags")
            response.raise_for_status()
            data = response.json()
            return [m["name"] for m in data.get("models", [])]
        except Exception as e:
            logger.error("Failed to list models: %s", e)
            return []

    def has_model(self, model: str | None = None) -> bool:
        """Check if the configured (or specified) model is available."""
        model = model or self._config.model
        models = self.list_models()
        return any(model in m for m in models)

    def chat(
        self,
        messages: list[dict[str, Any]],
        images: list[Path] | None = None,
        model: str | None = None,
        temperature: float | None = None,
        format_json: bool = True,
    ) -> OllamaResponse:
        """Send a chat completion request to Ollama.

        Args:
            messages: Chat messages in OpenAI format.
            images: Optional list of image paths to include (for multimodal models).
            model: Override the configured model.
            temperature: Override the configured temperature.
            format_json: Request JSON output format.

        Returns:
            OllamaResponse with parsed content.

        Raises:
            OllamaError: If all retries fail.
        """
        model = model or self._config.model
        temperature = temperature if temperature is not None else self._config.temperature

        # Encode images as base64 and attach to the last user message
        if images:
            encoded_images = []
            for img_path in images:
                encoded_images.append(self._encode_image(img_path))

            # Find last user message and attach images
            for msg in reversed(messages):
                if msg.get("role") == "user":
                    msg["images"] = encoded_images
                    break

        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
            },
        }

        if format_json:
            payload["format"] = "json"

        # Retry with exponential backoff
        last_error: Exception | None = None
        for attempt in range(1, self._config.max_retries + 1):
            try:
                start = time.monotonic()
                response = self._http.post("/api/chat", json=payload)
                elapsed = (time.monotonic() - start) * 1000

                response.raise_for_status()
                data = response.json()

                result = OllamaResponse(
                    content=data.get("message", {}).get("content", ""),
                    model=data.get("model", model),
                    total_duration_ms=data.get("total_duration", 0) / 1_000_000,  # ns → ms
                    eval_count=data.get("eval_count", 0),
                    raw=data,
                )

                logger.info(
                    "Ollama response in %.0fms (model=%s, tokens=%d)",
                    elapsed,
                    model,
                    result.eval_count,
                )
                return result

            except httpx.TimeoutException as e:
                last_error = e
                logger.warning(
                    "Ollama timeout (attempt %d/%d): %s",
                    attempt,
                    self._config.max_retries,
                    e,
                )
            except httpx.HTTPStatusError as e:
                last_error = e
                logger.warning(
                    "Ollama HTTP error %d (attempt %d/%d): %s",
                    e.response.status_code,
                    attempt,
                    self._config.max_retries,
                    e,
                )
            except httpx.ConnectError as e:
                last_error = e
                logger.error("Cannot connect to Ollama at %s: %s", self._base_url, e)
                raise OllamaError(f"Cannot connect to Ollama: {e}") from e

            # Exponential backoff: 1s, 2s, 4s
            if attempt < self._config.max_retries:
                delay = 2 ** (attempt - 1)
                logger.info("Retrying in %ds...", delay)
                time.sleep(delay)

        raise OllamaError(
            f"All {self._config.max_retries} attempts failed. Last error: {last_error}"
        )

    @staticmethod
    def _encode_image(path: Path) -> str:
        """Read and base64-encode an image file."""
        with open(path, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")

    def close(self) -> None:
        """Close the HTTP client."""
        if self._client is not None:
            self._client.close()
            self._client = None

    def __enter__(self) -> OllamaClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


class OllamaError(Exception):
    """Raised when Ollama communication fails after all retries."""
