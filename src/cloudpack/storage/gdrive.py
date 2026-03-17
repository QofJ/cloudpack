"""Google Drive storage backend for cloudpack."""

from pathlib import Path
from typing import Any, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload
from rich.console import Console
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
)

from . import StorageBackend

console = Console()

# Google Drive API scopes
SCOPES = ["https://www.googleapis.com/auth/drive.file"]

# Path for credentials and token
CREDENTIALS_FILE = "credentials.json"
TOKEN_FILE = "token.json"


class GoogleDriveBackend(StorageBackend):
    """Google Drive storage backend implementation."""

    def __init__(self, config_dir: Path):
        """
        Initialize the Google Drive backend.

        Args:
            config_dir: Directory to store credentials and token
        """
        self.config_dir = config_dir
        self.credentials_path = config_dir / CREDENTIALS_FILE
        self.token_path = config_dir / TOKEN_FILE
        self.service: Any = None
        self._root_folder_id: Optional[str] = None

    def is_authenticated(self) -> bool:
        """Check if valid credentials exist."""
        if not self.token_path.exists():
            return False

        try:
            creds = Credentials.from_authorized_user_file(str(self.token_path), SCOPES)
            if creds.valid:
                return True
            if creds.expired and creds.refresh_token:
                creds.refresh(Request())
                self._save_token(creds)
                return True
        except Exception:
            pass

        return False

    def authenticate(self) -> None:
        """Perform OAuth authentication flow."""
        self.config_dir.mkdir(parents=True, exist_ok=True)

        creds = None

        # Load existing token if available
        if self.token_path.exists():
            try:
                creds = Credentials.from_authorized_user_file(str(self.token_path), SCOPES)
            except Exception:
                creds = None

        # Refresh if expired
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                self._save_token(creds)
            except Exception:
                creds = None

        # Need new authorization
        if not creds or not creds.valid:
            if not self.credentials_path.exists():
                console.print(
                    "[yellow]Google Drive credentials not found.[/yellow]"
                )
                console.print(
                    "Please follow these steps:"
                )
                console.print(
                    "1. Go to https://console.cloud.google.com/"
                )
                console.print(
                    "2. Create a new project or select existing one"
                )
                console.print(
                    "3. Enable Google Drive API"
                )
                console.print(
                    "4. Go to 'Credentials' and create OAuth 2.0 Client ID"
                )
                console.print(
                    "   - Application type: Desktop app"
                )
                console.print(
                    "5. Download the credentials JSON file"
                )
                console.print(
                    f"6. Save it as: {self.credentials_path}"
                )
                raise FileNotFoundError(
                    f"Credentials file not found: {self.credentials_path}"
                )

            flow = InstalledAppFlow.from_client_secrets_file(
                str(self.credentials_path), SCOPES
            )

            # Run local server for OAuth callback
            console.print("[bold]Starting OAuth flow...[/bold]")
            try:
                creds = flow.run_local_server(port=0, open_browser=True)
            except Exception:
                # Fallback if browser can't be opened
                console.print("[yellow]Could not open browser automatically.[/yellow]")
                console.print("Please open the URL shown below in your browser.")
                creds = flow.run_local_server(port=0, open_browser=False)
            self._save_token(creds)
            console.print("[green]✓[/green] Authentication successful!")

        # Build service
        self.service = build("drive", "v3", credentials=creds)

    def _save_token(self, creds: Credentials) -> None:
        """Save credentials to token file."""
        self.token_path.write_text(creds.to_json())

    def _get_service(self) -> Any:
        """Get or create the Drive service."""
        if self.service is None:
            if not self.is_authenticated():
                raise RuntimeError("Not authenticated. Run 'cloudpack init' first.")

            creds = Credentials.from_authorized_user_file(str(self.token_path), SCOPES)
            if creds.expired and creds.refresh_token:
                creds.refresh(Request())
                self._save_token(creds)

            self.service = build("drive", "v3", credentials=creds)

        return self.service

    def find_folder(self, path: str) -> str | None:
        """
        Find a folder at the given path without creating it.

        Args:
            path: Folder path (e.g., "cloudpack/backups/documents")

        Returns:
            Folder ID or None if not found
        """
        service = self._get_service()
        parts = [p for p in path.split("/") if p]

        parent_id = None

        for part in parts:
            query = f"name='{part}' and mimeType='application/vnd.google-apps.folder'"
            if parent_id:
                query += f" and '{parent_id}' in parents"
            else:
                query += " and 'root' in parents"

            response = service.files().list(q=query, spaces="drive", fields="files(id, name)").execute()
            files = response.get("files", [])

            if not files:
                return None
            parent_id = files[0]["id"]

        return parent_id or "root"

    def find_or_create_folder(self, path: str) -> str:
        """
        Find or create a folder at the given path.

        Args:
            path: Folder path (e.g., "cloudpack/backups/documents")

        Returns:
            Folder ID
        """
        service = self._get_service()
        parts = [p for p in path.split("/") if p]

        parent_id = None  # Start from root

        for part in parts:
            # Search for folder with this name under parent
            query = f"name='{part}' and mimeType='application/vnd.google-apps.folder'"
            if parent_id:
                query += f" and '{parent_id}' in parents"
            else:
                query += " and 'root' in parents"

            response = service.files().list(q=query, spaces="drive", fields="files(id, name)").execute()
            files = response.get("files", [])

            if files:
                parent_id = files[0]["id"]
            else:
                # Create folder
                file_metadata = {
                    "name": part,
                    "mimeType": "application/vnd.google-apps.folder",
                }
                if parent_id:
                    file_metadata["parents"] = [parent_id]

                folder = service.files().create(body=file_metadata, fields="id").execute()
                parent_id = folder["id"]

        return parent_id or "root"

    def upload(self, local_path: Path, remote_path: str) -> str:
        """
        Upload a file to Google Drive.

        Args:
            local_path: Path to the local file
            remote_path: Remote path (e.g., "backups/documents/backup.tar.zst")

        Returns:
            File ID of the uploaded file
        """
        service = self._get_service()

        # Split into folder path and filename
        parts = remote_path.rsplit("/", 1)
        if len(parts) == 2:
            folder_path, filename = parts
            folder_id = self.find_or_create_folder(folder_path)
        else:
            filename = parts[0]
            folder_id = "root"

        file_metadata = {"name": filename, "parents": [folder_id]}

        file_size = local_path.stat().st_size
        media = MediaFileUpload(
            str(local_path),
            mimetype="application/octet-stream",
            resumable=True,
            chunksize=1024 * 1024,  # 1 MB chunks
        )

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("Uploading", total=file_size)

            request = service.files().create(
                body=file_metadata, media_body=media, fields="id"
            )

            response = None
            while response is None:
                status, response = request.next_chunk()
                if status:
                    progress.update(task, completed=status.resumable_progress)

        console.print(f"[green]✓[/green] Uploaded: {filename}")
        return response["id"]

    def download(self, remote_id: str, local_path: Path) -> None:
        """
        Download a file from Google Drive.

        Args:
            remote_id: Google Drive file ID
            local_path: Local path to save the file
        """
        service = self._get_service()

        # Get file metadata for size
        file_metadata = service.files().get(fileId=remote_id, fields="size, name").execute()
        file_size = int(file_metadata.get("size", 0))
        filename = file_metadata.get("name", "unknown")

        request = service.files().get_media(fileId=remote_id)

        local_path.parent.mkdir(parents=True, exist_ok=True)

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
        ) as progress:
            task = progress.add_task(f"Downloading {filename}", total=file_size)

            with local_path.open("wb") as f:
                downloader = MediaIoBaseDownload(f, request, chunksize=1024 * 1024)
                done = False
                while not done:
                    status, done = downloader.next_chunk()
                    if status:
                        progress.update(task, completed=int(status.progress() * file_size))

        console.print(f"[green]✓[/green] Downloaded: {filename}")

    def list_files(self, remote_path: str) -> list[dict]:
        """
        List files in a remote directory.

        Args:
            remote_path: Remote directory path

        Returns:
            List of file info dicts with keys: id, name, size, modified_time
        """
        service = self._get_service()

        folder_id = self.find_folder(remote_path)
        if folder_id is None:
            return []  # Folder doesn't exist, no files

        query = f"'{folder_id}' in parents and trashed = false"
        response = (
            service.files()
            .list(
                q=query,
                spaces="drive",
                fields="files(id, name, size, modifiedTime, mimeType)",
                orderBy="modifiedTime desc",
            )
            .execute()
        )

        files = response.get("files", [])

        # Filter to only show .tar.zst files
        result = []
        for f in files:
            if f["name"].endswith(".tar.zst"):
                result.append(
                    {
                        "id": f["id"],
                        "name": f["name"],
                        "size": int(f.get("size", 0)),
                        "modified_time": f.get("modifiedTime", ""),
                    }
                )

        return result

    def list_folders(self, remote_path: str) -> list[str]:
        """
        List subfolders in a remote directory.

        Args:
            remote_path: Remote directory path

        Returns:
            List of folder names
        """
        service = self._get_service()

        folder_id = self.find_folder(remote_path)
        if folder_id is None:
            return []

        query = (
            f"'{folder_id}' in parents and "
            f"mimeType='application/vnd.google-apps.folder' and trashed = false"
        )
        response = (
            service.files()
            .list(
                q=query,
                spaces="drive",
                fields="files(name)",
                orderBy="name",
            )
            .execute()
        )

        return [f["name"] for f in response.get("files", [])]

    def delete(self, remote_id: str) -> None:
        """
        Delete a file from Google Drive.

        Args:
            remote_id: Google Drive file ID
        """
        service = self._get_service()

        try:
            service.files().delete(fileId=remote_id).execute()
            console.print(f"[green]✓[/green] Deleted file: {remote_id}")
        except HttpError as e:
            if e.resp.status == 404:
                console.print(f"[yellow]File not found: {remote_id}[/yellow]")
            else:
                raise
