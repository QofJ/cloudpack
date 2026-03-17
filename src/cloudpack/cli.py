"""CLI entry point for cloudpack."""

import subprocess
import tempfile
from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.table import Table

from . import config, scheduler
from . import backup as backup_utils
from .storage import StorageBackend
from .storage.gdrive import GoogleDriveBackend

app = typer.Typer(help="定时备份工具 - Scheduled folder backup to cloud storage")
console = Console()


def validate_directory_path(path: str) -> Path:
    """Validate and resolve a directory path."""
    local_path = Path(path).expanduser().resolve()
    if not local_path.exists():
        console.print(f"[red]Error:[/red] Path does not exist: {local_path}")
        raise typer.Exit(1)
    if not local_path.is_dir():
        console.print(f"[red]Error:[/red] Path is not a directory: {local_path}")
        raise typer.Exit(1)
    return local_path


def require_auth(storage: StorageBackend) -> None:
    """Check authentication and exit if not authenticated."""
    if not storage.is_authenticated():
        console.print("[red]Error:[/red] Not authenticated. Run 'cloudpack init' first.")
        raise typer.Exit(1)


def get_storage_backend() -> StorageBackend:
    """Get the configured storage backend."""
    cfg = config.load_config()
    config_dir = config.get_config_dir()

    if cfg.provider == "gdrive":
        return GoogleDriveBackend(config_dir)
    else:
        raise ValueError(f"Unknown provider: {cfg.provider}")


def get_remote_path(local_path: Path, base_dir: str) -> str:
    """
    Get the remote path for a local path.

    Args:
        local_path: Local path being backed up
        base_dir: Base directory on remote storage

    Returns:
        Remote path string
    """
    folder_name = local_path.name
    return f"{base_dir}/{folder_name}"


@app.command()
def init() -> None:
    """Initialize configuration and authenticate with Google Drive."""
    console.print("[bold]Initializing cloudpack...[/bold]")

    # Ensure config directory exists
    config.ensure_config_dir()

    # Load or create config
    if config.get_config_path().exists():
        cfg = config.load_config()
    else:
        cfg = config.Config()

    # Ask for cloud base directory
    current_base = cfg.base_dir
    base_dir = typer.prompt(
        "Cloud base directory",
        default=current_base,
        show_default=True,
    )
    cfg.base_dir = base_dir

    # Save config
    config.save_config(cfg)
    console.print(f"[green]✓[/green] Config saved to {config.get_config_path()}")

    # Authenticate with Google Drive
    console.print("\n[bold]Setting up Google Drive authentication...[/bold]")
    storage = get_storage_backend()

    try:
        storage.authenticate()
        console.print("[green]✓[/green] Authentication successful!")
    except FileNotFoundError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    except Exception as e:
        console.print(f"[red]Authentication failed:[/red] {e}")
        raise typer.Exit(1)

    console.print(f"\n[bold green]Cloudpack is ready to use![/bold green]")
    console.print(f"Backups will be stored in: [cyan]{base_dir}/<folder_name>/[/cyan]")
    console.print("Try: cloudpack backup <path>")


@app.command()
def backup(
    path: Annotated[str, typer.Argument(help="Local directory path to backup")],
) -> None:
    """Backup a local directory to cloud storage."""
    local_path = validate_directory_path(path)

    cfg = config.load_config()
    storage = get_storage_backend()
    require_auth(storage)

    # Generate backup filename
    backup_name = backup_utils.generate_backup_name()
    remote_path = get_remote_path(local_path, cfg.base_dir)
    full_remote_path = f"{remote_path}/{backup_name}"

    console.print(f"[bold]Backing up:[/bold] {local_path}")

    # Compress to temp file
    with tempfile.NamedTemporaryFile(suffix=".tar.zst", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        # Compress
        backup_utils.compress(local_path, tmp_path)

        # Upload
        console.print("[bold]Uploading to cloud...[/bold]")
        file_id = storage.upload(tmp_path, full_remote_path)

        console.print(f"[green]✓[/green] Backup created: {backup_name}")

        # Clean up old versions
        console.print("[bold]Cleaning up old backups...[/bold]")
        cleanup_old_backups(storage, remote_path, cfg.keep_versions)

    finally:
        # Remove temp file
        if tmp_path.exists():
            tmp_path.unlink()


def cleanup_old_backups(
    storage: StorageBackend,
    remote_path: str,
    keep_versions: int,
) -> None:
    """Remove old backups, keeping only the specified number."""
    files = storage.list_files(remote_path)

    if len(files) <= keep_versions:
        console.print(f"  Keeping all {len(files)} backups")
        return

    # Files are sorted by modified_time desc, so delete from the end
    to_delete = files[keep_versions:]

    for f in to_delete:
        console.print(f"  Deleting old backup: {f['name']}")
        storage.delete(f["id"])

    console.print(f"[green]✓[/green] Removed {len(to_delete)} old backup(s)")


@app.command(name="list")
def list_backups(
    folder: Annotated[
        Optional[str],
        typer.Argument(help="Backup folder name (optional)")
    ] = None,
) -> None:
    """
    List backups in cloud storage.

    Without arguments: list all backup folders
    With folder name: list backup files in that folder
    """
    cfg = config.load_config()
    storage = get_storage_backend()
    require_auth(storage)

    if folder:
        # List backup files in specific folder
        remote_path = f"{cfg.base_dir}/{folder}"
        console.print(f"[bold]Backups in:[/bold] {folder}")
        console.print(f"[dim]Remote path: {remote_path}[/dim]\n")

        files = storage.list_files(remote_path)

        if not files:
            console.print("[yellow]No backups found.[/yellow]")
            return

        table = Table(title="Backups")
        table.add_column("Name", style="cyan")
        table.add_column("Size")
        table.add_column("Modified")

        for f in files:
            size_str = backup_utils.format_size(f["size"])
            modified = f["modified_time"].replace("T", " ").split(".")[0] if f["modified_time"] else "-"
            table.add_row(f["name"], size_str, modified)

        console.print(table)
    else:
        # List all backup folders
        console.print(f"[bold]Backup folders in:[/bold] {cfg.base_dir}\n")

        folders = storage.list_folders(cfg.base_dir)

        if not folders:
            console.print("[yellow]No backup folders found.[/yellow]")
            console.print("Run 'cloudpack backup <path>' to create a backup.")
            return

        for f in folders:
            console.print(f"  [cyan]{f}[/cyan]")

        console.print(f"\n[dim]Use 'cloudpack list <folder>' to see backups in a folder.[/dim]")


@app.command()
def restore(
    folder: Annotated[str, typer.Argument(help="Cloud backup folder name")],
    path: Annotated[
        str,
        typer.Argument(help="Local directory to restore to")
    ] = ".",
    version: Annotated[
        Optional[str],
        typer.Option("--version", "-v", help="Backup version (filename), default: latest")
    ] = None,
    flat: Annotated[
        bool,
        typer.Option("--flat", "-f", help="Extract directly to path without creating subfolder")
    ] = False,
) -> None:
    """
    Restore from cloud storage backup.

    Examples:
        cloudpack restore Documents
        cloudpack restore Documents /tmp/restore
        cloudpack restore Documents -v 2024-03-17_143052.tar.zst
        cloudpack restore Documents . --flat
    """
    cfg = config.load_config()
    storage = get_storage_backend()
    require_auth(storage)

    # Get backups from cloud
    remote_path = f"{cfg.base_dir}/{folder}"
    console.print(f"[bold]Restoring from:[/bold] {folder}")
    console.print(f"[dim]Remote path: {remote_path}[/dim]\n")

    files = storage.list_files(remote_path)
    if not files:
        console.print("[red]Error:[/red] No backups found.")
        raise typer.Exit(1)

    # Select backup version
    if version:
        matching = [f for f in files if f["name"] == version]
        if not matching:
            console.print(f"[red]Error:[/red] Backup not found: {version}")
            raise typer.Exit(1)
        backup_file = matching[0]
    else:
        backup_file = files[0]
        console.print(f"[dim]Using latest backup: {backup_file['name']}[/dim]")

    # Determine output path
    local_path = Path(path).expanduser().resolve()
    if flat:
        output_path = local_path
    else:
        output_path = local_path / folder

    console.print(f"[bold]Restoring:[/bold] {backup_file['name']}")

    # Download to temp file
    with tempfile.NamedTemporaryFile(suffix=".tar.zst", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        storage.download(backup_file["id"], tmp_path)
        backup_utils.decompress(tmp_path, output_path)
        console.print(f"[green]✓[/green] Restored to: {output_path}")
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


@app.command()
def schedule(
    path: Annotated[str, typer.Argument(help="Local directory path")],
    cron: Annotated[str, typer.Argument(help="Cron schedule (e.g., '0 2 * * *' for 2 AM daily)")],
) -> None:
    """Set up scheduled backup using systemd timer."""
    local_path = validate_directory_path(path)

    # Update config with schedule
    cfg = config.load_config()
    path_key = str(local_path)

    if path_key not in cfg.paths:
        cfg.paths[path_key] = config.PathConfig(path=local_path)

    cfg.paths[path_key].schedule = cron
    config.save_config(cfg)

    # Create systemd timer
    try:
        scheduler.schedule_backup(str(local_path), cron)
    except subprocess.CalledProcessError as e:
        console.print(f"[red]Error creating timer:[/red] {e}")
        raise typer.Exit(1)
    except FileNotFoundError:
        console.print("[red]Error:[/red] systemctl not found. Are you on a systemd system?")
        raise typer.Exit(1)


@app.command()
def unschedule(
    path: Annotated[str, typer.Argument(help="Local directory path")],
) -> None:
    """Remove scheduled backup timer."""
    local_path = Path(path).expanduser().resolve()

    # Update config
    cfg = config.load_config()
    path_key = str(local_path)

    if path_key in cfg.paths:
        cfg.paths[path_key].schedule = None
        config.save_config(cfg)

    # Remove systemd timer
    try:
        scheduler.unschedule_backup(str(local_path))
    except subprocess.CalledProcessError as e:
        console.print(f"[red]Error removing timer:[/red] {e}")
        raise typer.Exit(1)
    except FileNotFoundError:
        console.print("[red]Error:[/red] systemctl not found. Are you on a systemd system?")
        raise typer.Exit(1)


@app.command()
def timers() -> None:
    """List all scheduled backup timers."""
    try:
        scheduler.display_timers()
    except FileNotFoundError:
        console.print("[red]Error:[/red] systemctl not found. Are you on a systemd system?")
        raise typer.Exit(1)


@app.command()
def config_cmd() -> None:
    """Show current configuration."""
    config.show_config()


# Alias for config command
app.command(name="config")(config_cmd)


if __name__ == "__main__":
    app()
