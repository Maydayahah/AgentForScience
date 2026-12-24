"""Atomic artifact store with SHA256 manifest and path confinement."""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from pathlib import Path
from typing import Any

from .events import Redactor, utc_now

MANIFEST_SCHEMA = "1.0"


class ArtifactStore:
    def __init__(self, root: Path, redactor: Redactor | None = None) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.root / "manifest.jsonl"
        self.redactor = redactor or Redactor()

    def safe_path(self, relative: str) -> Path:
        if not relative or Path(relative).is_absolute():
            raise ValueError(f"invalid relative artifact path: {relative}")
        candidate = (self.root / relative).resolve()
        if candidate != self.root and self.root not in candidate.parents:
            raise ValueError(f"artifact path escapes store root: {relative}")
        return candidate

    def put(
        self,
        *,
        kind: str,
        relative_path: str,
        content: bytes,
        content_type: str,
        producer: str,
        parent_artifact_ids: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        artifact_id: str | None = None,
    ) -> dict[str, Any]:
        target = self.safe_path(relative_path)
        if target.exists():
            # Never overwrite an existing artifact: earlier manifest records must stay verifiable.
            digest_tag = hashlib.sha256(content).hexdigest()[:8]
            idx = 1
            original = target
            while target.exists():
                suffix = f"-{digest_tag}" if idx == 1 else f"-{digest_tag}-{idx}"
                target = original.with_name(f"{original.stem}{suffix}{original.suffix}")
                idx += 1
            relative_path = target.relative_to(self.root).as_posix()
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".tmp-" + uuid.uuid4().hex[:8])
        try:
            with tmp.open("wb") as fh:
                fh.write(content)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, target)
        finally:
            if tmp.exists():
                tmp.unlink()

        digest = hashlib.sha256(content).hexdigest()
        record: dict[str, Any] = {
            "schema_version": MANIFEST_SCHEMA,
            "artifact_id": artifact_id or str(uuid.uuid4()),
            "kind": kind,
            "relative_path": relative_path,
            "sha256": digest,
            "size_bytes": len(content),
            "content_type": content_type,
            "producer": producer,
            "parent_artifact_ids": parent_artifact_ids or [],
            "metadata": metadata or {},
            "created_utc": utc_now(),
        }
        clean = self.redactor.redact_obj(record)
        with self.manifest_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(clean, ensure_ascii=False, separators=(",", ":")) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        return clean

    def get(self, artifact_id: str) -> tuple[dict[str, Any], Path]:
        for record in self.records():
            if record["artifact_id"] == artifact_id:
                path = self.safe_path(record["relative_path"])
                return record, path
        raise KeyError(f"unknown artifact_id: {artifact_id}")

    def verify(self, artifact_id: str) -> bool:
        record, path = self.get(artifact_id)
        if not path.exists():
            return False
        return hashlib.sha256(path.read_bytes()).hexdigest() == record["sha256"]

    def records(self) -> list[dict[str, Any]]:
        if not self.manifest_path.exists():
            return []
        return [
            json.loads(line)
            for line in self.manifest_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
