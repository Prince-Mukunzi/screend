#!/bin/bash
# screend — Install Script
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
VENV_DIR="$SCRIPT_DIR/.venv"
LOG_DIR="$HOME/Library/Logs/screend"
OUTPUT_DIR="$HOME/Documents/screenshots"
CONFIG_DIR="$HOME/Library/Application Support/screend"

echo ""
echo "📸 screend — Installer"
echo "======================"
echo ""

# 1. Create virtual environment
echo "→ Creating Python virtual environment..."
if [ ! -d "$VENV_DIR" ]; then
    python3 -m venv "$VENV_DIR"
    echo "  ✓ Virtual environment created at $VENV_DIR"
else
    echo "  ✓ Virtual environment already exists"
fi

# 2. Install dependencies
echo "→ Installing dependencies..."
"$VENV_DIR/bin/pip" install --quiet --upgrade pip
"$VENV_DIR/bin/pip" install --quiet -e "$SCRIPT_DIR"
echo "  ✓ Dependencies installed"

# 3. Create output directories
echo "→ Creating output directories..."
mkdir -p "$OUTPUT_DIR"/{design,code,terminal,ai,meetings,docs,inspiration,uncategorized,archive}
echo "  ✓ Output directories at $OUTPUT_DIR"

# 4. Create log + config directories
echo "→ Creating system directories..."
mkdir -p "$LOG_DIR"
mkdir -p "$CONFIG_DIR"
echo "  ✓ Log directory at $LOG_DIR"
echo "  ✓ Config directory at $CONFIG_DIR"

# 5. Initialize database
echo "→ Initializing database..."
"$VENV_DIR/bin/python" -c "
from screend.config import get_config
from screend.database.models import init_database
config = get_config()
conn = init_database(config.db_path)
conn.close()
print(f'  ✓ Database at {config.db_path}')
"

# 6. Install launchd service
echo "→ Installing launchd service..."
"$VENV_DIR/bin/screend" install

# 7. Run doctor check
echo ""
echo "→ Running health check..."
"$VENV_DIR/bin/screend" doctor

echo ""
echo "======================"
echo "✅ Installation complete!"
echo ""
echo "screend is now running in the background."
echo ""
echo "Quick commands:"
echo "  screend status       — check daemon status"
echo "  screend doctor       — full health check"
echo "  screend search <q>   — search screenshots"
echo "  screend recent       — show recent screenshots"
echo "  screend logs         — view logs"
echo "  screend stop         — stop the daemon"
echo "  screend uninstall    — remove launchd service"
echo "======================"
echo ""
