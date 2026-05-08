# screend

Local-first screenshot organization daemon for macOS.

Watches for screenshots, OCRs them, intelligently renames them, categorizes them, and indexes everything for instant search. Optionally uses Ollama for AI-powered analysis.

## How It Works

```
Screenshot detected → Debounce → OCR (Vision) → Categorize → Rename → Move → Index
                                                      ↓
                                              Ollama (optional)
                                                      ↓
                                        { summary, category, tags }
```

screend runs as a background daemon. You install it, forget it exists, and your screenshots organize themselves.

## Features

- **Automatic detection** — watches `~/Desktop` and `~/Downloads` for new screenshots
- **Native OCR** — macOS Vision framework extracts text on-device in ~200ms
- **Smart naming** — renames `Screenshot 2024-01-15...` → `figma-pricing-modal-dark.png`
- **Categorization** — auto-sorts into `design/`, `code/`, `terminal/`, `ai/`, etc.
- **Full-text search** — SQLite FTS5 with porter stemming over OCR text, summaries, tags
- **AI analysis** — optional Ollama integration for semantic understanding
- **Raycast extension** — optional search and preview from Raycast
- **Privacy-first** — everything runs locally, no cloud, no telemetry

## Install

```bash
git clone https://github.com/Prince-Mukunzi/screend.git
cd screend
bash scripts/install.sh
```

Or manually:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
screend install    # Sets up launchd auto-start
screend doctor     # Verify everything works
```

## Usage

```bash
screend start          # Run watcher (foreground)
screend stop           # Stop running daemon
screend status         # Show daemon status
screend search "query" # Search screenshots
screend recent         # Show recent screenshots
screend doctor         # Health check
screend reindex        # Reprocess all screenshots
screend config         # Show configuration
screend logs           # Tail log file
screend install        # Install as launchd service
screend uninstall      # Remove launchd service
```

## AI is Optional

screend works perfectly without Ollama. Core functionality uses:

- Filesystem watching (`watchdog`)
- On-device OCR (macOS Vision framework)
- Deterministic categorization (keyword heuristics)
- SQLite FTS5 search

AI (Ollama) only enhances:

- Summary generation
- Semantic tags
- Improved naming
- AI-powered search expansion

To use AI: `brew install ollama && ollama pull gemma4:e2b && ollama serve`

To disable AI: set `ai.enabled: false` in your config.

## Folder Structure

```
~/Documents/screenshots/
├── design/         # Figma, Sketch, design tools
├── code/           # VS Code, editors, code
├── terminal/       # Terminal, shell output
├── ai/             # ChatGPT, Claude, AI tools
├── meetings/       # Zoom, Meet, video calls
├── docs/           # Notion, Docs, documentation
├── inspiration/    # Design inspiration, references
├── uncategorized/  # Couldn't determine category
└── archive/        # Old screenshots
```

## Configuration

Config file location: `~/Library/Application Support/screend/config.yaml`

```yaml
watch_folders:
  - ~/Desktop
  - ~/Downloads
output_dir: ~/Documents/screenshots
organization_mode: category  # category | date | project | hybrid
ai:
  enabled: true
  ollama:
    model: gemma4:e2b
    timeout: 30
```

Environment variables override config with `SCREEND_` prefix:
```bash
SCREEND_AI__OLLAMA__MODEL=gemma4:e4b
SCREEND_AI__ENABLED=false
```

## API

Local server at `http://127.0.0.1:7899` (for Raycast integration):

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/health` | GET | Health check |
| `/api/screenshots/recent` | GET | Recent screenshots |
| `/api/screenshots/{id}` | GET | Single screenshot |
| `/api/screenshots/search?q=` | GET | Full-text search |
| `/api/screenshots/ai-search` | POST | AI semantic search |
| `/api/screenshots/{id}/reprocess` | POST | Re-analyze screenshot |
| `/api/stats` | GET | Aggregate statistics |

## Raycast Extension

```bash
cd raycast-extension
npm install
npm run dev
```

## Architecture

```
src/screend/
├── cli.py              # Typer CLI
├── config.py           # YAML config loader
├── constants.py        # Shared constants
├── daemon.py           # PID lock, single-instance guard
├── pipeline.py         # Processing orchestrator
├── api.py              # Lightweight HTTP API (stdlib)
├── logging_config.py   # Structured logging
├── ai/
│   ├── analyzer.py     # OCR + AI orchestrator
│   ├── client.py       # Ollama HTTP client
│   └── prompts.py      # Prompt templates
├── database/
│   ├── models.py       # SQLite schema + FTS5
│   ├── repository.py   # CRUD operations
│   └── search.py       # Search engine
├── ocr/
│   └── vision.py       # macOS Vision OCR
├── organizer/
│   ├── mover.py        # Atomic file moves
│   └── renamer.py      # Filename sanitization
└── watcher/
    └── monitor.py      # Filesystem watcher
```

## Requirements

- macOS (Apple Silicon recommended)
- Python 3.11+
- [Ollama](https://ollama.com) (optional, for AI features)

## Uninstall

```bash
screend uninstall    # Remove launchd service
# Or: bash scripts/uninstall.sh
```

## License

MIT
