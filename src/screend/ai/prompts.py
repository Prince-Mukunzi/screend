"""Prompt templates for AI screenshot analysis.

Designed for Gemma 4 — optimized for deterministic JSON output.
"""

from __future__ import annotations

ANALYZE_SCREENSHOT = """You are a screenshot analysis assistant. Analyze the provided screenshot image and any OCR text below.

{ocr_section}

Respond with ONLY a valid JSON object:

{{
  "summary": "One clear sentence describing what this screenshot shows",
  "category": "EXACTLY one of: design | code | terminal | ai | meetings | docs | inspiration | uncategorized",
  "tags": ["tag1", "tag2", "tag3"],
  "app": "The application or website visible",
  "project": "Inferred project name or null",
  "filename": "kebab-case-descriptive-name"
}}

RULES:
- category: Code editors->code, Design tools->design, Terminal->terminal, ChatGPT/Claude->ai, Zoom/Meet->meetings, Notion/Docs->docs
- tags: 3-5 searchable keywords
- filename: lowercase kebab-case, max 6 words, no extension, no stopwords
  Examples: "figma-pricing-modal-dark", "stripe-webhook-error-logs"
"""

EXPAND_SEARCH_QUERY = """Expand this search query for a screenshot database.

Query: "{query}"

Respond with ONLY a valid JSON object:
{{
  "keywords": ["keyword1", "keyword2", "keyword3"],
  "categories": ["category1"],
  "apps": ["app1"]
}}
"""


def build_analysis_prompt(ocr_text: str = "") -> str:
    """Build analysis prompt with optional OCR context."""
    if ocr_text.strip():
        ocr_section = f"OCR Text:\n---\n{ocr_text[:2000]}\n---"
    else:
        ocr_section = "No OCR text extracted."
    return ANALYZE_SCREENSHOT.format(ocr_section=ocr_section)


def build_search_prompt(query: str) -> str:
    """Build search expansion prompt."""
    return EXPAND_SEARCH_QUERY.format(query=query)
