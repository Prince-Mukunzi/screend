# Changelog

All notable changes to screend will be documented in this file.

## [2.0.0] — 2026-05-08

### Breaking Changes
- Renamed from `smart-screenshot-organizer` / `smartss` to `screend`
- CLI command changed from `smartss` to `screend`
- Config env prefix changed from `SMARTSS_` to `SCREEND_`
- launchd labels changed from `com.smartss.*` to `com.screend`
- Database paths moved to `~/Library/Application Support/screend/`
- Config location moved to `~/Library/Application Support/screend/config.yaml`
- Database schema bumped to v2 (FTS5 with porter stemming, denormalized tags)
- AI config moved under `ai:` section in config

### Added
- `screend stop` — stop running daemon
- `screend status` — show daemon status and summary
- `screend recent` — show recently processed screenshots
- `screend install` — install as launchd service (replaces manual plist management)
- `screend uninstall` — remove launchd service
- `screend logs` — tail log file
- `screend version` — show version
- `--json` flag on `search` and `recent` commands
- Single-instance PID file lock (prevents duplicate daemons)
- Sleep/wake resilience (automatic observer restart)
- OCR-only heuristic categorization (works without AI)
- OCR-only filename derivation (no more "screenshot-unanalyzed")
- Porter stemming in FTS5 search ("designing" matches "design")
- Tags included in full-text search index
- Atomic file moves (os.rename with cross-device fallback)
- Pre-move file existence checks
- Bounded processed-file set with TTL eviction
- Config validation at load time
- Rich markup stripping from file logs
- `ProcessType: Background` in launchd plist

### Removed
- FastAPI dependency (replaced with stdlib http.server)
- uvicorn dependency
- Pillow dependency (image dimensions via CGImageSource)
- rapidfuzz dependency (FTS5-only search with LIKE fallback)
- sentence-transformers optional dependency (unused embeddings table)
- `test-ollama` command (merged into `doctor`)
- `--daemon` flag (use `screend install` for background operation)
- Separate API launchd service (merged into single daemon)
- Embeddings table (premature, unused)

### Changed
- Single daemon process (watcher + API in one process)
- Config resolution: macOS-native paths instead of project-root relative
- Lazy Ollama client (no connection until first use)
- Improved error messages with actionable fix suggestions
- FTS5 search with LIKE fallback instead of in-memory fuzzy scan
- Tags stored as denormalized text column (eliminates N+1 queries)

## [1.0.0] — 2026-05-08

Initial working version as `smart-screenshot-organizer`.
