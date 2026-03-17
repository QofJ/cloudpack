"""Compression and decompression logic for cloudpack backups."""

import tarfile
from datetime import datetime
from pathlib import Path

import zstandard as zstd
from rich.console import Console
from rich.progress import BarColumn, Progress, TaskProgressColumn, TextColumn, TimeElapsedColumn

console = Console()

# Chunk size for compression (1 MB)
CHUNK_SIZE = 1024 * 1024


def generate_backup_name() -> str:
    """Generate a backup filename with timestamp."""
    return datetime.now().strftime("%Y-%m-%d_%H%M%S") + ".tar.zst"


def compress(source: Path, output: Path | None = None) -> Path:
    """
    Compress a directory into a .tar.zst archive.

    Args:
        source: Path to the source directory
        output: Output file path (defaults to source_name_timestamp.tar.zst in temp dir)

    Returns:
        Path to the created archive
    """
    source = source.resolve()

    if not source.exists():
        raise FileNotFoundError(f"Source path does not exist: {source}")

    if not source.is_dir():
        raise ValueError(f"Source path is not a directory: {source}")

    if output is None:
        output = Path.cwd() / generate_backup_name()

    output = output.resolve()

    console.print(f"[bold]Compressing:[/bold] {source}")
    console.print(f"[bold]Output:[/bold] {output}")

    # Collect files once to avoid double traversal
    files = [f for f in source.rglob("*") if f.is_file()]
    total_size = sum(f.stat().st_size for f in files)

    cctx = zstd.ZstdCompressor(level=3)

    with Progress(
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Compressing", total=total_size)
        bytes_processed = 0

        with output.open("wb") as f_out:
            with cctx.stream_writer(f_out) as compressor:
                with tarfile.open(mode="w|", fileobj=compressor) as tar:
                    for item in files:
                        arcname = item.relative_to(source)
                        tarinfo = tar.gettarinfo(item, arcname=arcname)
                        tar.addfile(tarinfo)

                        with item.open("rb") as f_in:
                            while chunk := f_in.read(CHUNK_SIZE):
                                tar.fileobj.write(chunk)
                                bytes_processed += len(chunk)
                                progress.update(task, completed=bytes_processed)

    compressed_size = output.stat().st_size
    ratio = total_size / compressed_size if compressed_size > 0 else 0

    console.print(
        f"[green]✓[/green] Compressed {total_size:,} bytes → {compressed_size:,} bytes "
        f"(ratio: {ratio:.2f}x)"
    )

    return output


def decompress(archive: Path, output: Path) -> None:
    """
    Decompress a .tar.zst archive to a directory.

    Args:
        archive: Path to the .tar.zst archive
        output: Directory to extract contents to
    """
    archive = archive.resolve()
    output = output.resolve()

    if not archive.exists():
        raise FileNotFoundError(f"Archive does not exist: {archive}")

    if not archive.suffixes[-2:] == [".tar", ".zst"]:
        raise ValueError(f"Invalid archive format: {archive}. Expected .tar.zst")

    output.mkdir(parents=True, exist_ok=True)

    console.print(f"[bold]Decompressing:[/bold] {archive}")
    console.print(f"[bold]Output:[/bold] {output}")

    archive_size = archive.stat().st_size

    dctx = zstd.ZstdDecompressor()

    with Progress(
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Decompressing", total=archive_size)

        with archive.open("rb") as f_in:
            with dctx.stream_reader(f_in) as reader:
                with tarfile.open(mode="r|", fileobj=reader) as tar:
                    for member in tar:
                        tar.extract(member, output)
                        progress.update(task, completed=f_in.tell())

    console.print(f"[green]✓[/green] Extracted to {output}")


def get_backup_size(archive: Path) -> int:
    """Get the size of a backup archive in bytes."""
    return archive.stat().st_size


def format_size(size_bytes: int) -> str:
    """Format a size in bytes to human-readable string."""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"
