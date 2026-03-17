"""Storage backends for cloudpack."""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional


class StorageBackend(ABC):
    """Abstract base class for storage backends."""

    @abstractmethod
    def authenticate(self) -> None:
        """Perform authentication flow."""
        ...

    @abstractmethod
    def is_authenticated(self) -> bool:
        """Check if already authenticated."""
        ...

    @abstractmethod
    def upload(self, local_path: Path, remote_path: str) -> str:
        """
        Upload a file to the remote storage.

        Args:
            local_path: Path to the local file
            remote_path: Remote path (relative to base_dir)

        Returns:
            Remote file ID
        """
        ...

    @abstractmethod
    def download(self, remote_id: str, local_path: Path) -> None:
        """
        Download a file from remote storage.

        Args:
            remote_id: Remote file ID
            local_path: Local path to save the file
        """
        ...

    @abstractmethod
    def list_files(self, remote_path: str) -> list[dict]:
        """
        List files in a remote directory.

        Args:
            remote_path: Remote directory path (relative to base_dir)

        Returns:
            List of file info dicts with keys: id, name, size, modified_time
        """
        ...

    @abstractmethod
    def list_folders(self, remote_path: str) -> list[str]:
        """
        List subfolders in a remote directory.

        Args:
            remote_path: Remote directory path (relative to base_dir)

        Returns:
            List of folder names
        """
        ...

    @abstractmethod
    def delete(self, remote_id: str) -> None:
        """
        Delete a file from remote storage.

        Args:
            remote_id: Remote file ID
        """
        ...

    @abstractmethod
    def find_or_create_folder(self, path: str) -> str:
        """
        Find or create a folder at the given path.

        Args:
            path: Folder path (relative to base_dir)

        Returns:
            Folder ID
        """
        ...
