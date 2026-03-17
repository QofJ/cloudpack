"""Systemd timer management for cloudpack."""

import subprocess
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.table import Table

console = Console()

# Systemd user directory
SYSTEMD_USER_DIR = Path.home() / ".config" / "systemd" / "user"


def get_service_name(path: str) -> str:
    """Generate a systemd-safe service name from a path."""
    # Replace / and ~ with dashes, remove leading dashes
    safe_name = path.replace("/", "-").replace("~", "").strip("-")
    # Also handle home path
    safe_name = safe_name.replace("home-", "").lstrip("-")
    if not safe_name:
        safe_name = "root"
    return f"cloudpack-backup-{safe_name}"


def ensure_systemd_dir() -> None:
    """Ensure systemd user directory exists."""
    SYSTEMD_USER_DIR.mkdir(parents=True, exist_ok=True)


def parse_cron(cron: str) -> str:
    """
    Parse a cron expression into systemd OnCalendar format.

    Args:
        cron: Standard 5-field cron expression (minute hour dom month dow)

    Returns:
        systemd OnCalendar string
    """
    parts = cron.split()
    if len(parts) != 5:
        raise ValueError(f"Invalid cron expression: {cron}")

    minute, hour, dom, month, dow = parts

    # Build OnCalendar string
    # systemd uses: DayOfWeek Year-Month-Day Hour:Minute:Second
    if dom == "*" and month == "*":
        calendar = f"*-*-* {hour}:{minute}:00"
    else:
        calendar = f"*-{month.zfill(2)}-{dom.zfill(2)} {hour}:{minute}:00"

    # Handle day of week
    if dow != "*":
        dow_map = {
            "0": "Sun", "1": "Mon", "2": "Tue", "3": "Wed",
            "4": "Thu", "5": "Fri", "6": "Sat", "7": "Sun",
        }
        dow_names = [dow_map[d.strip()] for d in dow.split(",") if d.strip() in dow_map]
        if dow_names:
            calendar = f"{','.join(dow_names)} {calendar}"

    return calendar


def create_timer_files(
    path: str,
    cron: str,
    service_name: Optional[str] = None,
) -> tuple[Path, Path]:
    """
    Create systemd timer and service files.

    Args:
        path: Path to backup
        cron: Cron schedule expression
        service_name: Optional custom service name

    Returns:
        Tuple of (timer_path, service_path)
    """
    ensure_systemd_dir()

    if service_name is None:
        service_name = get_service_name(path)

    on_calendar = parse_cron(cron)

    # Create service file
    service_content = f"""[Unit]
Description=Cloudpack backup for {path}
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
Environment="PATH=/usr/local/bin:/usr/bin:%h/.local/bin"
ExecStart=cloudpack backup "{path}"

[Install]
WantedBy=default.target
"""

    # Create timer file
    timer_content = f"""[Unit]
Description=Cloudpack backup timer for {path}

[Timer]
OnCalendar={on_calendar}
Persistent=true

[Install]
WantedBy=timers.target
"""

    service_path = SYSTEMD_USER_DIR / f"{service_name}.service"
    timer_path = SYSTEMD_USER_DIR / f"{service_name}.timer"

    service_path.write_text(service_content)
    timer_path.write_text(timer_content)

    return timer_path, service_path


def remove_timer_files(service_name: str) -> tuple[Path, Path]:
    """
    Remove systemd timer and service files.

    Args:
        service_name: Service name (without extension)

    Returns:
        Tuple of (timer_path, service_path) that were removed
    """
    timer_path = SYSTEMD_USER_DIR / f"{service_name}.timer"
    service_path = SYSTEMD_USER_DIR / f"{service_name}.service"

    for p in [timer_path, service_path]:
        if p.exists():
            p.unlink()

    return timer_path, service_path


def reload_daemon() -> None:
    """Reload systemd user daemon."""
    subprocess.run(
        ["systemctl", "--user", "daemon-reload"],
        check=True,
        capture_output=True,
    )


def enable_timer(service_name: str) -> None:
    """Enable and start a systemd timer."""
    subprocess.run(
        ["systemctl", "--user", "enable", "--now", f"{service_name}.timer"],
        check=True,
        capture_output=True,
    )


def disable_timer(service_name: str) -> None:
    """Disable and stop a systemd timer."""
    subprocess.run(
        ["systemctl", "--user", "disable", "--now", f"{service_name}.timer"],
        check=True,
        capture_output=True,
    )


def list_timers() -> list[dict]:
    """List all cloudpack systemd timers."""
    result = subprocess.run(
        ["systemctl", "--user", "list-timers", "--all", "--output=json"],
        capture_output=True,
        text=True,
    )

    timers = []
    if result.returncode == 0 and result.stdout:
        import json

        all_timers = json.loads(result.stdout)
        for timer in all_timers:
            unit = timer.get("unit", "")
            if unit.startswith("cloudpack-backup-") and unit.endswith(".timer"):
                timers.append(
                    {
                        "unit": unit,
                        "next_run": timer.get("next_elapse", ""),
                        "last_run": timer.get("last_trigger", ""),
                        "active": timer.get("active_state", ""),
                    }
                )

    return timers


def display_timers() -> None:
    """Display cloudpack timers in a table."""
    timers = list_timers()

    if not timers:
        console.print("[yellow]No scheduled backups found.[/yellow]")
        return

    table = Table(title="Scheduled Backups")
    table.add_column("Timer", style="cyan")
    table.add_column("Next Run")
    table.add_column("Last Run")
    table.add_column("Status")

    for timer in timers:
        status = "[green]active[/green]" if timer["active"] == "active" else "[red]inactive[/red]"
        table.add_row(
            timer["unit"],
            timer["next_run"] or "-",
            timer["last_run"] or "-",
            status,
        )

    console.print(table)


def schedule_backup(path: str, cron: str) -> None:
    """
    Create and enable a systemd timer for backup.

    Args:
        path: Path to backup
        cron: Cron schedule expression
    """
    service_name = get_service_name(path)

    console.print(f"[bold]Creating timer for:[/bold] {path}")
    console.print(f"[bold]Schedule:[/bold] {cron}")

    timer_path, service_path = create_timer_files(path, cron, service_name)

    console.print(f"[dim]Created: {timer_path}[/dim]")
    console.print(f"[dim]Created: {service_path}[/dim]")

    reload_daemon()
    enable_timer(service_name)

    console.print(f"[green]✓[/green] Timer enabled: {service_name}.timer")


def unschedule_backup(path: str) -> None:
    """
    Disable and remove a systemd timer for backup.

    Args:
        path: Path that was scheduled for backup
    """
    service_name = get_service_name(path)

    console.print(f"[bold]Removing timer for:[/bold] {path}")

    try:
        disable_timer(service_name)
    except subprocess.CalledProcessError:
        # Timer might not exist, continue
        pass

    remove_timer_files(service_name)
    reload_daemon()

    console.print(f"[green]✓[/green] Timer removed: {service_name}.timer")
