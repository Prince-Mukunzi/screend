"""CLI interface for screend — local-first screenshot organization daemon."""

from __future__ import annotations

import json as json_mod
import queue
import signal
import subprocess
import sys
import threading
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from screend import __version__

app = typer.Typer(
    name="screend",
    help="📸 screend — local-first screenshot organization daemon for macOS",
    no_args_is_help=True,
)
console = Console()


# ── Exit codes ────────────────────────────────────────────────────────────────
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_CONFIG_ERROR = 2
EXIT_ALREADY_RUNNING = 3


def _get_config():
    from screend.config import get_config
    return get_config()


def _setup_logging():
    from screend.logging_config import setup_logging
    config = _get_config()
    return setup_logging(config.log_dir, config.log_level)


# ── Core Commands ─────────────────────────────────────────────────────────────


@app.command()
def start() -> None:
    """Start the screenshot watcher and processing pipeline (foreground).

    For background operation, use 'screend install' to set up launchd.
    """
    logger = _setup_logging()
    config = _get_config()

    from screend.api import start_api_thread
    from screend.ai.analyzer import ScreenshotAnalyzer
    from screend.daemon import acquire_lock, release_lock
    from screend.database.repository import ScreenshotRepository
    from screend.organizer.mover import ensure_category_folders
    from screend.pipeline import ProcessingPipeline
    from screend.watcher.monitor import ScreenshotMonitor

    # Single-instance guard
    if not acquire_lock():
        console.print("[red]Another screend instance is already running.[/red]")
        console.print("Run [bold]screend status[/bold] to check, or [bold]screend stop[/bold] to stop it.")
        raise typer.Exit(EXIT_ALREADY_RUNNING)

    console.print(f"\n[bold cyan]📸 screend v{__version__}[/bold cyan]\n")

    # Initialize components
    ensure_category_folders(config)
    repo = ScreenshotRepository(config.db_path)
    analyzer = ScreenshotAnalyzer(config)

    # Check AI status
    if config.ai.enabled:
        ready, msg = analyzer.is_ready()
        if ready:
            console.print(f"  [green]✓[/green] AI: {config.ollama.model}")
        else:
            console.print(f"  [yellow]⚠[/yellow] AI: {msg} (OCR-only mode)")
    else:
        console.print("  [dim]○[/dim] AI: disabled (OCR-only mode)")

    console.print(f"  [green]✓[/green] Database: {config.db_path}")
    console.print(f"  [green]✓[/green] Output: {config.output_dir}")
    for folder in config.watch_folders:
        console.print(f"  [green]✓[/green] Watching: {folder}")

    # Start API server in background thread
    if config.serve_api:
        start_api_thread(port=config.api_port, repo=repo)
        console.print(f"  [green]✓[/green] API: http://127.0.0.1:{config.api_port}")

    # Create processing queue and pipeline
    processing_queue: queue.Queue[Path] = queue.Queue()
    pipeline = ProcessingPipeline(config, repo, analyzer)
    pipeline.start_workers(processing_queue, num_workers=config.max_concurrent_processing)

    # Start watcher
    monitor = ScreenshotMonitor(config, processing_queue)
    monitor.start()

    console.print("\n[bold green]🚀 Running![/bold green] Waiting for screenshots...\n")
    console.print("[dim]Press Ctrl+C to stop[/dim]\n")

    # Graceful shutdown
    stop_event = threading.Event()

    def _shutdown(signum, frame):
        console.print("\n[yellow]Shutting down...[/yellow]")
        stop_event.set()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    try:
        stop_event.wait()
    finally:
        monitor.stop()
        pipeline.stop()
        analyzer.close()
        repo.close()
        release_lock()
        console.print("[green]Stopped cleanly.[/green]")


@app.command()
def stop() -> None:
    """Stop the running screend daemon."""
    from screend.daemon import is_running, read_pid, stop_running

    if not is_running():
        console.print("[yellow]screend is not running.[/yellow]")
        raise typer.Exit(EXIT_OK)

    pid = read_pid()
    if stop_running():
        console.print(f"[green]Sent stop signal to screend (pid {pid}).[/green]")
    else:
        console.print("[red]Failed to stop screend.[/red]")
        raise typer.Exit(EXIT_ERROR)


@app.command()
def status() -> None:
    """Show daemon status and summary info."""
    _setup_logging()
    config = _get_config()

    from screend.daemon import is_running, read_pid

    console.print(f"\n[bold cyan]📸 screend v{__version__}[/bold cyan]\n")

    # Daemon status
    pid = read_pid()
    if pid:
        console.print(f"  [green]●[/green] Daemon: running (pid {pid})")
    else:
        console.print(f"  [red]●[/red] Daemon: not running")

    # Database count
    try:
        from screend.database.repository import ScreenshotRepository
        repo = ScreenshotRepository(config.db_path)
        count = repo.get_all_count()
        console.print(f"  [green]✓[/green] Screenshots indexed: {count}")
        repo.close()
    except Exception:
        console.print(f"  [dim]○[/dim] Database: not initialized")

    # API check
    if config.serve_api:
        import httpx
        try:
            r = httpx.get(f"http://127.0.0.1:{config.api_port}/api/health", timeout=2)
            if r.status_code == 200:
                console.print(f"  [green]✓[/green] API: http://127.0.0.1:{config.api_port}")
            else:
                console.print(f"  [red]✗[/red] API: not responding")
        except Exception:
            console.print(f"  [red]✗[/red] API: not reachable")

    console.print()


@app.command()
def process(
    file_path: str = typer.Argument(..., help="Path to screenshot to process"),
) -> None:
    """Manually process a single screenshot file."""
    _setup_logging()
    config = _get_config()

    from screend.ai.analyzer import ScreenshotAnalyzer
    from screend.database.repository import ScreenshotRepository
    from screend.organizer.mover import ensure_category_folders
    from screend.pipeline import ProcessingPipeline

    path = Path(file_path).expanduser().resolve()
    if not path.exists():
        console.print(f"[red]File not found: {path}[/red]")
        raise typer.Exit(EXIT_ERROR)

    ensure_category_folders(config)
    repo = ScreenshotRepository(config.db_path)
    analyzer = ScreenshotAnalyzer(config)
    pipeline = ProcessingPipeline(config, repo, analyzer)

    with console.status("Processing..."):
        result = pipeline.process_single(path)

    if result:
        record = repo.get_by_id(result)
        if record:
            console.print(f"\n[green]✅ Done![/green]")
            console.print(f"  Name: [bold]{record.renamed_name}[/bold]")
            console.print(f"  Category: {record.category}")
            console.print(f"  Summary: {record.summary}")
            console.print(f"  Tags: {', '.join(record.tags)}")
            console.print(f"  Path: {record.current_path}")
    else:
        console.print("[red]Processing failed. Check logs.[/red]")

    analyzer.close()
    repo.close()


@app.command()
def search(
    query: str = typer.Argument(..., help="Search query"),
    limit: int = typer.Option(10, "--limit", "-n", help="Max results"),
    json: bool = typer.Option(False, "--json", help="Output as JSON"),
) -> None:
    """Search screenshots by text, tags, or content."""
    _setup_logging()
    config = _get_config()

    from screend.database.models import init_database
    from screend.database.search import SearchEngine

    conn = init_database(config.db_path)
    lock = threading.Lock()
    engine = SearchEngine(conn, lock)

    results = engine.search(query, limit=limit)

    if not results:
        if json:
            console.print("[]")
        else:
            console.print(f"[yellow]No results for '{query}'[/yellow]")
        return

    if json:
        data = [
            {**r.screenshot.to_dict(), "score": r.score, "match_source": r.match_source}
            for r in results
        ]
        console.print(json_mod.dumps(data, indent=2, default=str))
        return

    table = Table(title=f"Results for '{query}'", show_lines=True)
    table.add_column("#", style="dim", width=3)
    table.add_column("Name", style="cyan", max_width=40)
    table.add_column("Category", style="green", width=14)
    table.add_column("Summary", max_width=50)
    table.add_column("Score", style="yellow", width=6)

    for i, r in enumerate(results, 1):
        table.add_row(
            str(i),
            r.screenshot.renamed_name,
            r.screenshot.category,
            (r.screenshot.summary or "")[:50],
            f"{r.score:.2f}",
        )

    console.print(table)
    conn.close()


@app.command()
def recent(
    limit: int = typer.Option(10, "--limit", "-n", help="Number of results"),
    json: bool = typer.Option(False, "--json", help="Output as JSON"),
) -> None:
    """Show recently processed screenshots."""
    _setup_logging()
    config = _get_config()

    from screend.database.repository import ScreenshotRepository

    repo = ScreenshotRepository(config.db_path)
    records = repo.get_recent(limit=limit)

    if not records:
        console.print("[yellow]No screenshots indexed yet.[/yellow]")
        repo.close()
        return

    if json:
        console.print(json_mod.dumps([r.to_dict() for r in records], indent=2, default=str))
        repo.close()
        return

    table = Table(title="Recent Screenshots", show_lines=True)
    table.add_column("#", style="dim", width=3)
    table.add_column("Name", style="cyan", max_width=40)
    table.add_column("Category", style="green", width=14)
    table.add_column("Summary", max_width=50)
    table.add_column("Created", style="dim", width=16)

    for i, r in enumerate(records, 1):
        table.add_row(
            str(i),
            r.renamed_name,
            r.category,
            (r.summary or "")[:50],
            (r.created_at or "")[:16],
        )

    console.print(table)
    repo.close()


@app.command()
def stats() -> None:
    """Show screenshot statistics."""
    _setup_logging()
    config = _get_config()

    from screend.database.repository import ScreenshotRepository

    repo = ScreenshotRepository(config.db_path)
    s = repo.get_stats()

    console.print(f"\n[bold cyan]📊 Screenshot Statistics[/bold cyan]\n")
    console.print(f"  Total screenshots: [bold]{s['total']}[/bold]\n")

    if s["by_category"]:
        table = Table(title="By Category")
        table.add_column("Category", style="cyan")
        table.add_column("Count", style="green", justify="right")
        for cat, count in s["by_category"].items():
            table.add_row(cat, str(count))
        console.print(table)

    if s["by_app"]:
        table = Table(title="By App")
        table.add_column("App", style="cyan")
        table.add_column("Count", style="green", justify="right")
        for app_name, count in s["by_app"].items():
            table.add_row(app_name or "unknown", str(count))
        console.print(table)

    repo.close()


@app.command()
def doctor() -> None:
    """Check system health — Ollama, database, folders, config."""
    _setup_logging()
    config = _get_config()

    console.print(f"\n[bold cyan]🩺 Health Check[/bold cyan]\n")
    all_ok = True

    # Python
    console.print(f"  [green]✓[/green] Python {sys.version.split()[0]}")

    # Config
    errors = config.validate()
    if errors:
        for err in errors:
            console.print(f"  [red]✗[/red] Config: {err}")
            all_ok = False
    else:
        console.print(f"  [green]✓[/green] Config loaded")

    # Watch folders
    for folder in config.watch_folders:
        folder = Path(folder).expanduser()
        if folder.exists():
            console.print(f"  [green]✓[/green] Watch folder: {folder}")
        else:
            console.print(f"  [red]✗[/red] Watch folder missing: {folder}")
            all_ok = False

    # Output directory
    output = config.output_dir
    if output.exists():
        console.print(f"  [green]✓[/green] Output dir: {output}")
    else:
        console.print(f"  [yellow]⚠[/yellow] Output dir will be created: {output}")

    # Database
    try:
        from screend.database.repository import ScreenshotRepository
        repo = ScreenshotRepository(config.db_path)
        count = repo.get_all_count()
        console.print(f"  [green]✓[/green] Database: {count} screenshots indexed")
        repo.close()
    except Exception as e:
        console.print(f"  [red]✗[/red] Database error: {e}")
        all_ok = False

    # AI / Ollama
    if config.ai.enabled:
        from screend.ai.client import OllamaClient
        client = OllamaClient(config.ollama)
        if client.is_available():
            console.print(f"  [green]✓[/green] Ollama running at {config.ollama.base_url}")
            if client.has_model():
                console.print(f"  [green]✓[/green] Model: {config.ollama.model}")
            else:
                console.print(f"  [yellow]⚠[/yellow] Model not found: {config.ollama.model}")
                models = client.list_models()
                if models:
                    console.print(f"      Available: {', '.join(models)}")
                console.print("      Fix: ollama pull " + config.ollama.model)
        else:
            console.print(f"  [yellow]⚠[/yellow] Ollama not running (AI features unavailable)")
            console.print("      Fix: brew install ollama && ollama serve")
        client.close()
    else:
        console.print("  [dim]○[/dim] AI: disabled (OCR-only mode)")

    # OCR
    try:
        import Vision  # noqa: F401
        console.print(f"  [green]✓[/green] macOS Vision framework available")
    except ImportError:
        console.print(f"  [yellow]⚠[/yellow] pyobjc-framework-Vision not installed")

    # Daemon
    from screend.daemon import is_running, read_pid
    pid = read_pid()
    if pid:
        console.print(f"  [green]✓[/green] Daemon running (pid {pid})")
    else:
        console.print(f"  [dim]○[/dim] Daemon not running")

    console.print()
    if all_ok:
        console.print("[bold green]All checks passed! ✅[/bold green]\n")
    else:
        console.print("[bold yellow]Some checks need attention. See above. ⚠️[/bold yellow]\n")


@app.command()
def reindex(
    folder: str = typer.Option(None, "--folder", "-f", help="Folder to reindex"),
) -> None:
    """Reprocess all screenshots in the output directory."""
    _setup_logging()
    config = _get_config()

    from screend.ai.analyzer import ScreenshotAnalyzer
    from screend.constants import SUPPORTED_EXTENSIONS
    from screend.database.repository import ScreenshotRepository
    from screend.pipeline import ProcessingPipeline

    target = Path(folder).expanduser() if folder else config.output_dir
    if not target.exists():
        console.print(f"[red]Directory not found: {target}[/red]")
        raise typer.Exit(EXIT_ERROR)

    # Find all images
    images = [
        f for f in target.rglob("*")
        if f.suffix.lower() in SUPPORTED_EXTENSIONS and f.is_file()
    ]

    if not images:
        console.print(f"[yellow]No images found in {target}[/yellow]")
        return

    console.print(f"Found [bold]{len(images)}[/bold] images to reindex")

    repo = ScreenshotRepository(config.db_path)
    analyzer = ScreenshotAnalyzer(config)
    pipeline = ProcessingPipeline(config, repo, analyzer)

    success = 0
    for i, img in enumerate(images, 1):
        console.print(f"[dim][{i}/{len(images)}][/dim] {img.name}")
        result = pipeline.process_single(img)
        if result:
            success += 1

    console.print(f"\n[green]Reindexed {success}/{len(images)} screenshots[/green]")
    analyzer.close()
    repo.close()


@app.command()
def config() -> None:
    """Show current configuration."""
    cfg = _get_config()
    console.print(f"\n[bold cyan]⚙️  Configuration[/bold cyan]\n")
    console.print(f"  Watch folders: {[str(f) for f in cfg.watch_folders]}")
    console.print(f"  Output dir: {cfg.output_dir}")
    console.print(f"  Organization: {cfg.organization_mode}")
    console.print(f"  AI enabled: {cfg.ai.enabled}")
    console.print(f"  AI model: {cfg.ollama.base_url} / {cfg.ollama.model}")
    console.print(f"  AI fallback: {cfg.ai.fallback}")
    console.print(f"  Database: {cfg.db_path}")
    console.print(f"  Log dir: {cfg.log_dir}")
    console.print(f"  API: {'enabled' if cfg.serve_api else 'disabled'} (port {cfg.api_port})")
    console.print(f"  Notifications: {cfg.notifications}")
    console.print(f"  Debounce: {cfg.debounce_seconds}s")
    console.print()


# ── Service Management ────────────────────────────────────────────────────────


@app.command()
def install() -> None:
    """Install screend as a launchd service (auto-start on login)."""
    import plistlib

    launch_agents = Path.home() / "Library" / "LaunchAgents"
    plist_path = launch_agents / "com.screend.plist"
    log_dir = _get_config().log_dir

    # Find python executable
    python_path = sys.executable
    working_dir = str(Path(__file__).resolve().parent.parent.parent)

    plist_data = {
        "Label": "com.screend",
        "ProgramArguments": [python_path, "-m", "screend", "start"],
        "WorkingDirectory": working_dir,
        "KeepAlive": True,
        "RunAtLoad": True,
        "ProcessType": "Background",
        "LimitLoadToSessionType": "Aqua",
        "StandardOutPath": str(log_dir / "screend.stdout.log"),
        "StandardErrorPath": str(log_dir / "screend.stderr.log"),
        "ThrottleInterval": 30,
        "EnvironmentVariables": {
            "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
        },
    }

    # Ensure directories
    launch_agents.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)

    # Unload if already loaded
    subprocess.run(
        ["launchctl", "unload", str(plist_path)],
        capture_output=True,
    )

    # Write plist
    with open(plist_path, "wb") as f:
        plistlib.dump(plist_data, f)

    # Load
    result = subprocess.run(
        ["launchctl", "load", str(plist_path)],
        capture_output=True,
        text=True,
    )

    if result.returncode == 0:
        console.print(f"[green]✓[/green] Installed and started: {plist_path}")
        console.print(f"  screend will auto-start on login.")
        console.print(f"  Run [bold]screend status[/bold] to verify.")
    else:
        console.print(f"[red]✗[/red] Failed to load: {result.stderr}")
        raise typer.Exit(EXIT_ERROR)


@app.command()
def uninstall() -> None:
    """Uninstall screend launchd service."""
    plist_path = Path.home() / "Library" / "LaunchAgents" / "com.screend.plist"

    if not plist_path.exists():
        console.print("[yellow]screend service is not installed.[/yellow]")
        return

    subprocess.run(
        ["launchctl", "unload", str(plist_path)],
        capture_output=True,
    )
    plist_path.unlink(missing_ok=True)

    console.print("[green]✓[/green] Service uninstalled.")
    console.print()
    console.print("[dim]The following were NOT removed (manual cleanup):[/dim]")
    console.print(f"  Screenshots: ~/Documents/screenshots/")
    console.print(f"  Database: ~/Library/Application Support/screend/")
    console.print(f"  Logs: ~/Library/Logs/screend/")


@app.command()
def logs(
    follow: bool = typer.Option(True, "--follow/--no-follow", "-f/-F", help="Follow log output"),
    lines: int = typer.Option(50, "--lines", "-n", help="Number of lines to show"),
) -> None:
    """View screend logs."""
    config = _get_config()
    log_file = config.log_dir / "screend.log"

    if not log_file.exists():
        console.print(f"[yellow]No log file found at {log_file}[/yellow]")
        return

    cmd = ["tail"]
    if follow:
        cmd.append("-f")
    cmd.extend(["-n", str(lines), str(log_file)])

    try:
        subprocess.run(cmd)
    except KeyboardInterrupt:
        pass


@app.command()
def version() -> None:
    """Show screend version."""
    console.print(f"screend {__version__}")
