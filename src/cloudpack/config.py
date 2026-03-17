"""Configuration management for cloudpack."""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from rich.console import Console

console = Console()

DEFAULT_CONFIG_DIR = Path.home() / ".config" / "cloudpack"
DEFAULT_CONFIG_FILE = DEFAULT_CONFIG_DIR / "config.toml"


@dataclass
class PathConfig:
    """Configuration for a specific backup path."""

    path: Path
    enabled: bool = True
    schedule: Optional[str] = None
    keep_versions: Optional[int] = None
    remote_name: Optional[str] = None  # Remote folder name, defaults to path basename


@dataclass
class Config:
    """Main configuration for cloudpack."""

    provider: str = "gdrive"
    base_dir: str = "cloudpack"
    keep_versions: int = 5
    paths: dict[str, PathConfig] = field(default_factory=dict)


def get_config_path() -> Path:
    """Get the path to the config file."""
    return DEFAULT_CONFIG_FILE


def get_config_dir() -> Path:
    """Get the config directory."""
    return DEFAULT_CONFIG_DIR


def ensure_config_dir() -> None:
    """Ensure config directory exists."""
    DEFAULT_CONFIG_DIR.mkdir(parents=True, exist_ok=True)


def load_config() -> Config:
    """
    Load configuration from file.

    Returns default config if file doesn't exist.
    """
    config = Config()

    if not DEFAULT_CONFIG_FILE.exists():
        return config

    with DEFAULT_CONFIG_FILE.open("rb") as f:
        data = tomllib.load(f)

    # Load default section
    if "default" in data:
        default = data["default"]
        config.provider = default.get("provider", config.provider)
        config.base_dir = default.get("base_dir", config.base_dir)
        config.keep_versions = default.get("keep_versions", config.keep_versions)

    # Load paths section
    if "paths" in data:
        for path_str, path_data in data["paths"].items():
            path = Path(path_str).expanduser()
            pc = PathConfig(
                path=path,
                enabled=path_data.get("enabled", True),
                schedule=path_data.get("schedule"),
                keep_versions=path_data.get("keep_versions"),
                remote_name=path_data.get("remote_name"),
            )
            config.paths[path_str] = pc

    return config


def save_config(config: Config) -> None:
    """Save configuration to file."""
    ensure_config_dir()

    lines = [
        "# Cloudpack configuration",
        "",
        "[default]",
        f'provider = "{config.provider}"',
        f'base_dir = "{config.base_dir}"',
        f"keep_versions = {config.keep_versions}",
        "",
    ]

    if config.paths:
        lines.append("[paths]")
        for path_str, pc in config.paths.items():
            lines.append("")
            lines.append(f'[paths."{path_str}"]')
            lines.append(f"enabled = {str(pc.enabled).lower()}")
            if pc.schedule:
                lines.append(f'schedule = "{pc.schedule}"')
            if pc.keep_versions is not None:
                lines.append(f"keep_versions = {pc.keep_versions}")
            if pc.remote_name:
                lines.append(f'remote_name = "{pc.remote_name}"')

    with DEFAULT_CONFIG_FILE.open("w") as f:
        f.write("\n".join(lines) + "\n")


def show_config() -> None:
    """Display current configuration."""
    if not DEFAULT_CONFIG_FILE.exists():
        console.print("[yellow]No configuration file found.[/yellow]")
        console.print(f"Config location: {DEFAULT_CONFIG_FILE}")
        return

    console.print(f"[bold]Config file:[/bold] {DEFAULT_CONFIG_FILE}")
    console.print()

    config = load_config()
    console.print(f"[bold]Provider:[/bold] {config.provider}")
    console.print(f"[bold]Base directory:[/bold] {config.base_dir}")
    console.print(f"[bold]Keep versions:[/bold] {config.keep_versions}")

    if config.paths:
        console.print()
        console.print("[bold]Backup paths:[/bold]")
        for path_str, pc in config.paths.items():
            status = "[green]enabled[/green]" if pc.enabled else "[red]disabled[/red]"
            console.print(f"  {path_str} ({status})")
            if pc.schedule:
                console.print(f"    Schedule: {pc.schedule}")
            if pc.keep_versions is not None:
                console.print(f"    Keep versions: {pc.keep_versions}")
