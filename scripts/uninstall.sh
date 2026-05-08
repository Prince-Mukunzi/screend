#!/bin/bash
# screend — Uninstall Script
set -euo pipefail

LAUNCH_AGENTS="$HOME/Library/LaunchAgents"

echo ""
echo "📸 screend — Uninstaller"
echo "========================"
echo ""

# 1. Stop and unload launchd service
echo "→ Stopping service..."
launchctl unload "$LAUNCH_AGENTS/com.screend.plist" 2>/dev/null || true
rm -f "$LAUNCH_AGENTS/com.screend.plist"
echo "  ✓ Service stopped and removed"

echo ""
echo "========================"
echo "✅ Service uninstalled."
echo ""
echo "The following were NOT removed (manual cleanup):"
echo "  - Screenshots: ~/Documents/screenshots/"
echo "  - Database: ~/Library/Application Support/screend/"
echo "  - Logs: ~/Library/Logs/screend/"
echo "  - Virtual env: .venv/"
echo "========================"
echo ""
