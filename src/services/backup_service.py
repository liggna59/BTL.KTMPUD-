"""Local-First encrypted (.efbak) backup, safety restore, and optional Google Drive sync."""

from __future__ import annotations

import os
import re
import shutil
import sqlite3
import tempfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from src.core.errors import AppError, ErrorCode
from src.core.models import AuditLogDTO
from src.infra.crypto_aes import (
    EFBAK_MAGIC,
    decrypt_efbak_to_file,
    encrypt_file_to_efbak,
)
from src.infra.logger import setup_logger
from src.repositories.interfaces import IUnitOfWork


class ICloudBackupUploader(Protocol):
    """Port for optional encrypted ``.efbak`` cloud synchronization."""

    def upload_encrypted_backup(self, efbak_path: Path) -> str:
        """Upload ONLY an authenticated ``.efbak`` archive and return remote file ID."""


class GoogleDriveBackupUploader:
    """Optional Google Drive uploader using ``scope='https://www.googleapis.com/auth/drive.file'``."""

    DRIVE_FILE_SCOPE = "https://www.googleapis.com/auth/drive.file"

    def __init__(self, token_json_path: Path, folder_id: str | None = None) -> None:
        self._token_json_path = token_json_path
        self._folder_id = folder_id

    def upload_encrypted_backup(self, efbak_path: Path) -> str:
        """Upload ONLY ``.efbak`` encrypted file to personal Google Drive."""
        if efbak_path.suffix.lower() != ".efbak":
            raise AppError(
                ErrorCode.ERR_INVALID_INPUT,
                "Chỉ được phép đồng bộ tệp .efbak đã mã hóa AES-256-GCM.",
            )
        header = efbak_path.read_bytes()[: len(EFBAK_MAGIC)]
        if header != EFBAK_MAGIC:
            raise AppError(ErrorCode.ERR_BACKUP_AUTH_FAILED)

        from google.oauth2.credentials import Credentials  # type: ignore[import-not-found]
        from googleapiclient.discovery import build  # type: ignore[import-not-found]
        from googleapiclient.http import MediaFileUpload  # type: ignore[import-not-found]

        creds = Credentials.from_authorized_user_file(
            str(self._token_json_path),
            scopes=[self.DRIVE_FILE_SCOPE],
        )
        service = build("drive", "v3", credentials=creds, cache_discovery=False)
        metadata: dict[str, object] = {"name": efbak_path.name}
        if self._folder_id:
            metadata["parents"] = [self._folder_id]
        media = MediaFileUpload(str(efbak_path), mimetype="application/octet-stream")
        created = service.files().create(body=metadata, media_body=media, fields="id").execute()
        return str(created["id"])


class BackupResultDTO(BaseModel):
    """Result DTO after creating an encrypted ``.efbak`` backup."""

    model_config = ConfigDict(frozen=True)

    backup_path: Path
    deleted_old_count: int = 0
    cloud_file_id: str | None = None


class RestoreResultDTO(BaseModel):
    """Result DTO after restoring a database from ``.efbak``."""

    model_config = ConfigDict(frozen=True)

    restored_db_path: Path
    safety_backup_path: Path | None = None
    integrity_status: str = "ok"


class BackupService:
    """Service orchestrating SQL Server / SQLite hot backup, AES-256-GCM ``.efbak``, and restore."""

    def __init__(
        self,
        sqlite_db_path: Path,
        uow_factory: Callable[[], IUnitOfWork] | None = None,
        *,
        db_provider: str = "sqlite",
        sqlserver_conn_str: str | None = None,
    ) -> None:
        self._sqlite_db_path = sqlite_db_path
        self._uow_factory = uow_factory
        self._db_provider = db_provider.strip().lower()
        self._sqlserver_conn_str = sqlserver_conn_str
        self._logger = setup_logger()

    def create_backup(
        self,
        password: str,
        backup_dir: Path,
        *,
        max_keep: int = 30,
        cloud_uploader: ICloudBackupUploader | None = None,
    ) -> BackupResultDTO:
        """Create a consistent DB snapshot, encrypt to ``.efbak``, and rotate old backups."""
        if max_keep < 1:
            raise AppError(
                ErrorCode.ERR_INVALID_INPUT,
                "Số lượng bản sao lưu tối đa phải >= 1.",
            )
        if self._db_provider != "sqlserver" and not self._sqlite_db_path.exists():
            raise AppError(
                ErrorCode.ERR_INVALID_INPUT,
                f"Không tìm thấy cơ sở dữ liệu nguồn: {self._sqlite_db_path}",
            )

        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_efbak = backup_dir / f"SaoLuu_{stamp}.efbak"
        suffix_idx = 1
        while out_efbak.exists():
            out_efbak = backup_dir / f"SaoLuu_{stamp}_{suffix_idx}.efbak"
            suffix_idx += 1

        with tempfile.TemporaryDirectory(prefix="ef_bak_") as tmp_dir:
            if self._db_provider == "sqlserver":
                snapshot_bak = Path(tmp_dir) / "snapshot.bak"
                self._sqlserver_backup(snapshot_bak)
                encrypt_file_to_efbak(snapshot_bak, out_efbak, password)
            else:
                snapshot_db = Path(tmp_dir) / "snapshot.db"
                self._sqlite_hot_copy(self._sqlite_db_path, snapshot_db)
                encrypt_file_to_efbak(snapshot_db, out_efbak, password)

        deleted_count = self._rotate_backups(backup_dir, max_keep=max_keep)

        if self._uow_factory is not None:
            with self._uow_factory() as uow:
                uow.audit_logs.add(
                    AuditLogDTO(
                        action_type="BACKUP",
                        ref_code=out_efbak.name,
                        detail_json='{"status":"encrypted_efbak_created"}',
                    )
                )

        cloud_file_id: str | None = None
        if cloud_uploader is not None:
            cloud_file_id = cloud_uploader.upload_encrypted_backup(out_efbak)

        self._logger.info("Backup created: %s", out_efbak.name)
        return BackupResultDTO(
            backup_path=out_efbak,
            deleted_old_count=deleted_count,
            cloud_file_id=cloud_file_id,
        )

    def restore_backup(
        self,
        efbak_path: Path,
        password: str,
        *,
        safety_backup_dir: Path | None = None,
    ) -> RestoreResultDTO:
        """Verify & decrypt ``.efbak`` first, write ``safety_backup``, then replace live DB."""
        with tempfile.TemporaryDirectory(prefix="ef_res_") as tmp_dir:
            tmp_dir_path = Path(tmp_dir)
            if self._db_provider == "sqlserver":
                decrypted_bak = tmp_dir_path / "restored.bak"
                decrypt_efbak_to_file(efbak_path, decrypted_bak, password)
                safe_dir = safety_backup_dir or (efbak_path.parent / "safety_backups")
                safe_dir.mkdir(parents=True, exist_ok=True)
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                safety_path = safe_dir / f"safety_backup_{stamp}.bak"
                self._sqlserver_backup(safety_path)
                self._sqlserver_restore(decrypted_bak)
                self._logger.info("SQL Server database restored from %s", efbak_path.name)
                return RestoreResultDTO(
                    restored_db_path=safety_path.parent,
                    safety_backup_path=safety_path,
                    integrity_status="ok",
                )

            decrypted_db = tmp_dir_path / "restored.db"
            decrypt_efbak_to_file(efbak_path, decrypted_db, password)

            # Verify valid SQLite file BEFORE touching the live DB
            self._verify_sqlite_file(decrypted_db)

            safety_path = None
            if self._sqlite_db_path.exists():
                safe_dir = safety_backup_dir or (self._sqlite_db_path.parent / "safety_backups")
                safe_dir.mkdir(parents=True, exist_ok=True)
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                safety_path = safe_dir / f"safety_backup_{stamp}.db"
                self._sqlite_hot_copy(self._sqlite_db_path, safety_path)

            self._sqlite_db_path.parent.mkdir(parents=True, exist_ok=True)
            for sidecar in ("-wal", "-shm"):
                sidecar_path = Path(f"{self._sqlite_db_path}{sidecar}")
                if sidecar_path.exists():
                    sidecar_path.unlink()

            staged_live = self._sqlite_db_path.with_suffix(".db.restore_tmp")
            shutil.copyfile(decrypted_db, staged_live)
            os.replace(staged_live, self._sqlite_db_path)

            integrity = self._verify_sqlite_file(self._sqlite_db_path)

        self._logger.info("Database restored from %s", efbak_path.name)
        return RestoreResultDTO(
            restored_db_path=self._sqlite_db_path,
            safety_backup_path=safety_path,
            integrity_status=integrity,
        )

    def _sqlserver_master_and_db(self) -> tuple[str, str]:
        conn_str = self._sqlserver_conn_str or os.getenv("SQLSERVER_CONN_STR", "")
        if not conn_str:
            raise AppError(ErrorCode.ERR_INVALID_INPUT, "Thiếu chuỗi kết nối SQL Server.")
        m = re.search(r"Database\s*=\s*([^;]+)", conn_str, flags=re.IGNORECASE)
        db_name = m.group(1).strip() if m else "QuanLyBanHangDB"
        master_conn = re.sub(
            r"Database\s*=\s*[^;]+", "Database=master", conn_str, flags=re.IGNORECASE
        )
        return master_conn, db_name

    def _sqlserver_backup(self, dst_bak: Path) -> None:
        import pyodbc  # type: ignore[import-not-found]

        master_conn, db_name = self._sqlserver_master_and_db()
        conn = pyodbc.connect(master_conn, autocommit=True)
        try:
            cur = conn.cursor()
            cur.execute(
                f"BACKUP DATABASE [{db_name}] TO DISK = ? WITH FORMAT, INIT, COPY_ONLY;",
                (str(dst_bak.resolve()),),
            )
            while cur.nextset():
                pass
        finally:
            conn.close()

    def _sqlserver_restore(self, src_bak: Path) -> None:
        import pyodbc  # type: ignore[import-not-found]

        master_conn, db_name = self._sqlserver_master_and_db()
        conn = pyodbc.connect(master_conn, autocommit=True)
        try:
            cur = conn.cursor()
            cur.execute(f"ALTER DATABASE [{db_name}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE;")
            try:
                cur.execute(
                    f"RESTORE DATABASE [{db_name}] FROM DISK = ? WITH REPLACE;",
                    (str(src_bak.resolve()),),
                )
                while cur.nextset():
                    pass
            finally:
                cur.execute(f"ALTER DATABASE [{db_name}] SET MULTI_USER;")
        except Exception as exc:
            raise AppError(ErrorCode.ERR_BACKUP_AUTH_FAILED) from exc
        finally:
            conn.close()

    @staticmethod
    def _list_efbak_files(backup_dir: Path) -> list[Path]:
        """List managed encrypted backups."""
        return list(backup_dir.glob("SaoLuu_*.efbak"))

    def latest_backup_time(self, backup_dir: Path) -> datetime | None:
        """Return modification timestamp of newest encrypted backup or None."""
        if not backup_dir.exists():
            return None
        files = self._list_efbak_files(backup_dir)
        if not files:
            return None
        newest = max(files, key=lambda p: p.stat().st_mtime)
        return datetime.fromtimestamp(newest.stat().st_mtime)

    @staticmethod
    def _sqlite_hot_copy(src_path: Path, dst_path: Path) -> None:
        src_conn = sqlite3.connect(str(src_path))
        dst_conn = sqlite3.connect(str(dst_path))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()

    @staticmethod
    def _verify_sqlite_file(db_path: Path) -> str:
        header = db_path.read_bytes()[:16]
        if header != b"SQLite format 3\x00":
            raise AppError(ErrorCode.ERR_BACKUP_AUTH_FAILED)
        conn = sqlite3.connect(str(db_path))
        try:
            row = conn.execute("PRAGMA integrity_check;").fetchone()
            status = str(row[0]) if row is not None else "failed"
            if status.lower() != "ok":
                raise AppError(ErrorCode.ERR_BACKUP_AUTH_FAILED)
            return status
        except sqlite3.DatabaseError as exc:
            raise AppError(ErrorCode.ERR_BACKUP_AUTH_FAILED) from exc
        finally:
            conn.close()

    @classmethod
    def _rotate_backups(cls, backup_dir: Path, *, max_keep: int) -> int:
        files = sorted(
            cls._list_efbak_files(backup_dir),
            key=lambda p: (p.stat().st_mtime, p.name),
            reverse=True,
        )
        removed = 0
        for stale in files[max_keep:]:
            stale.unlink(missing_ok=True)
            removed += 1
        return removed
