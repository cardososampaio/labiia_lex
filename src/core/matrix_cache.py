"""Persistent, atomic cache for sparse corpus matrices."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import tempfile
import time
from typing import Any, Dict, Optional, Sequence

from scipy import sparse

from .preparation_revision import PreparationRevision, fingerprint


@dataclass(frozen=True)
class MatrixCacheEntry:
    """A validated matrix and the identifiers needed to interpret it."""

    matrix: sparse.csr_matrix
    row_ids: tuple[int, ...]
    vocabulary: tuple[str, ...]
    revision_id: str
    params: Dict[str, Any]
    stage: str
    revision: PreparationRevision


class MatrixCache:
    """Disk-backed cache with atomic sparse matrix and manifest publication."""

    SCHEMA_VERSION = 1
    DEFAULT_MAX_BYTES = 2 * 1024 * 1024 * 1024
    DEFAULT_MAX_AGE_DAYS = 60
    _STAGE_SCOPES = {
        # A DTM is derived from the prepared corpus and its matrix options;
        # analysis-only settings must not force it to be rebuilt.
        "matrix": ("source_digest", "extraction_digest", "preparation_digest"),
        "extraction": ("source_digest", "extraction_digest"),
        "preparation": ("source_digest", "extraction_digest", "preparation_digest"),
        "analysis": (
            "source_digest",
            "extraction_digest",
            "preparation_digest",
            "analysis_digest",
        ),
        "presentation": (
            "source_digest",
            "extraction_digest",
            "preparation_digest",
            "analysis_digest",
        ),
    }

    def __init__(self, cache_dir: Optional[Path] = None) -> None:
        self.cache_dir = Path(cache_dir or Path.home() / ".labiialex" / "matrix_cache")
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def build_key(
        self,
        revision: PreparationRevision,
        *,
        params: Optional[Dict[str, Any]] = None,
        stage: str = "matrix",
    ) -> str:
        """Build a key from the revision scopes and matrix parameters."""
        normalized_stage = self._normalize_stage(stage)
        scope_values = {
            scope: getattr(revision, scope)
            for scope in self._STAGE_SCOPES[normalized_stage]
        }
        return fingerprint(
            {
                "cache_schema": self.SCHEMA_VERSION,
                "stage": normalized_stage,
                "revision": scope_values,
                "params": params or {},
            }
        )

    def get(self, key: str) -> Optional[MatrixCacheEntry]:
        """Load and validate one complete cache entry, or return ``None``."""
        safe_key = self._safe_key(key)
        manifest_path = self.cache_dir / f"{safe_key}.json"
        matrix_path = self.cache_dir / f"{safe_key}.npz"
        if not manifest_path.is_file() or not matrix_path.is_file():
            return None
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if int(manifest.get("schema", 0)) != self.SCHEMA_VERSION:
                return None
            if str(manifest.get("key", "")) != safe_key:
                return None
            revision = PreparationRevision.from_dict(manifest.get("revision", {}))
            if str(manifest.get("revision_id", "")) != revision.revision_id:
                return None
            stage = self._normalize_stage(str(manifest.get("stage", "matrix")))
            params = dict(manifest.get("params", {}) or {})
            if self.build_key(revision, params=params, stage=stage) != safe_key:
                return None
            matrix = sparse.load_npz(matrix_path).tocsr()
            shape = tuple(int(value) for value in manifest.get("shape", []))
            row_ids = tuple(int(value) for value in manifest.get("row_ids", []))
            vocabulary = tuple(str(value) for value in manifest.get("vocabulary", []))
            if shape != matrix.shape or len(row_ids) != matrix.shape[0] or len(vocabulary) != matrix.shape[1]:
                return None
            return MatrixCacheEntry(
                matrix=matrix,
                row_ids=row_ids,
                vocabulary=vocabulary,
                revision_id=str(manifest.get("revision_id", "")),
                params=params,
                stage=stage,
                revision=revision,
            )
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, EOFError):
            return None

    def put(
        self,
        key: str,
        matrix: sparse.spmatrix,
        *,
        revision: PreparationRevision,
        row_ids: Sequence[int],
        vocabulary: Sequence[str],
        params: Optional[Dict[str, Any]] = None,
        stage: str = "matrix",
    ) -> MatrixCacheEntry:
        """Atomically publish a sparse matrix and its interpretation manifest."""
        safe_key = self._safe_key(key)
        normalized_stage = self._normalize_stage(stage)
        expected_key = self.build_key(revision, params=params, stage=normalized_stage)
        if safe_key != expected_key:
            raise ValueError("chave não corresponde à revisão, parâmetros ou etapa")
        csr = sparse.csr_matrix(matrix)
        normalized_rows = tuple(int(value) for value in row_ids)
        normalized_vocabulary = tuple(str(value) for value in vocabulary)
        if csr.shape != (len(normalized_rows), len(normalized_vocabulary)):
            raise ValueError("dimensões da matriz não correspondem aos mapas")

        manifest = {
            "schema": self.SCHEMA_VERSION,
            "key": safe_key,
            "stage": normalized_stage,
            "revision": revision.to_dict(),
            "revision_id": revision.revision_id,
            "params": dict(params or {}),
            "shape": [int(csr.shape[0]), int(csr.shape[1])],
            "nnz": int(csr.nnz),
            "row_ids": list(normalized_rows),
            "vocabulary": list(normalized_vocabulary),
            "created_at": time.time(),
        }
        matrix_path = self.cache_dir / f"{safe_key}.npz"
        manifest_path = self.cache_dir / f"{safe_key}.json"
        self._atomic_save_npz(csr, matrix_path)
        try:
            self._atomic_write_json(manifest, manifest_path)
        except BaseException:
            try:
                matrix_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        self.prune()
        return MatrixCacheEntry(
            matrix=csr,
            row_ids=normalized_rows,
            vocabulary=normalized_vocabulary,
            revision_id=revision.revision_id,
            params=dict(params or {}),
            stage=normalized_stage,
            revision=revision,
        )

    def invalidate(self, key: str) -> None:
        """Remove one cache entry and any orphan temporary files."""
        safe_key = self._safe_key(key)
        for suffix in (".json", ".npz"):
            try:
                (self.cache_dir / f"{safe_key}{suffix}").unlink(missing_ok=True)
            except OSError:
                continue

    def clear(self) -> None:
        """Remove published cache entries while retaining the cache directory."""
        for path in self.cache_dir.glob("*.*"):
            if path.suffix in {".json", ".npz"}:
                try:
                    path.unlink()
                except OSError:
                    continue

    def prune(
        self,
        *,
        max_bytes: int = DEFAULT_MAX_BYTES,
        max_age_days: int = DEFAULT_MAX_AGE_DAYS,
    ) -> None:
        """Drop old/inactive entries until the regenerable cache fits its bound."""
        now = time.time()
        age_limit = max(1, int(max_age_days)) * 86400
        manifests = []
        for manifest_path in self.cache_dir.glob("*.json"):
            try:
                payload = json.loads(manifest_path.read_text(encoding="utf-8"))
                created = float(payload.get("created_at", manifest_path.stat().st_mtime))
                if now - created > age_limit:
                    self.invalidate(manifest_path.stem)
                    continue
                matrix_path = self.cache_dir / f"{manifest_path.stem}.npz"
                size = manifest_path.stat().st_size + (matrix_path.stat().st_size if matrix_path.exists() else 0)
                manifests.append((manifest_path, size, created))
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                self.invalidate(manifest_path.stem)
        total = sum(size for _path, size, _created in manifests)
        for manifest_path, size, _created in sorted(manifests, key=lambda item: item[2]):
            if total <= int(max_bytes):
                break
            self.invalidate(manifest_path.stem)
            total -= size

    @staticmethod
    def _normalize_stage(stage: str) -> str:
        normalized = str(stage or "").strip().lower()
        if normalized not in MatrixCache._STAGE_SCOPES:
            raise ValueError(f"stage de cache inválido: {stage!r}")
        return normalized

    @staticmethod
    def _safe_key(key: str) -> str:
        value = str(key or "").strip().lower()
        if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
            raise ValueError("chave de cache inválida")
        return value

    @staticmethod
    def _atomic_save_npz(matrix: sparse.csr_matrix, target: Path) -> None:
        temp_name = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=target.parent,
                prefix=f".{target.stem}.",
                suffix=".npz",
                delete=False,
            ) as handle:
                temp_name = Path(handle.name)
            sparse.save_npz(temp_name, matrix)
            # Windows may reject fsync on a read-only descriptor; the cache
            # file is complete here, so reopen it read/write only to flush it.
            with temp_name.open("r+b") as handle:
                os.fsync(handle.fileno())
            os.replace(temp_name, target)
            MatrixCache._fsync_directory(target.parent)
        finally:
            if temp_name is not None:
                try:
                    temp_name.unlink(missing_ok=True)
                except OSError:
                    pass

    @staticmethod
    def _atomic_write_json(payload: Dict[str, Any], target: Path) -> None:
        temp_name = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=target.parent,
                prefix=f".{target.stem}.",
                suffix=".json",
                delete=False,
            ) as handle:
                temp_name = Path(handle.name)
                json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, target)
            MatrixCache._fsync_directory(target.parent)
        finally:
            if temp_name is not None:
                try:
                    temp_name.unlink(missing_ok=True)
                except OSError:
                    pass

    @staticmethod
    def _fsync_directory(directory: Path) -> None:
        if os.name == "nt":
            return
        try:
            descriptor = os.open(directory, os.O_RDONLY)
        except OSError:
            return
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


__all__ = ["MatrixCache", "MatrixCacheEntry"]
