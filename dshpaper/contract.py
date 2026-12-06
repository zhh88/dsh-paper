"""
Tool Contract v1: deterministic tool input/output envelope and evidence hashing.

Zero third-party dependencies. The model never fills cryptographic fields;
only deterministic Python code computes artifact_hash and evidence hashes.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

SCHEMA_VERSION = "dsh-tc/1.0"
STATUS_VALUES = ("ok", "error", "blocked")
SOURCE_STAGE_VALUES = ("preprint", "accepted", "proceedings", "unknown")
PAPER_UID_RE = re.compile(r"^\d{4}-[a-z0-9]+-[a-z0-9-]+-[0-9a-f]{8}$")
SHA256_RE = re.compile(r"^sha256:[0-9a-f]{64}$")

StatusType = Literal["ok", "error", "blocked"]
SourceStageType = Literal["preprint", "accepted", "proceedings", "unknown"]


def sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def sha256_file(file_path: str | Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def canonical_json_bytes(obj: Any) -> bytes:
    return json.dumps(
        obj,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def sha256_json(obj: Any) -> str:
    return sha256_bytes(canonical_json_bytes(obj))


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_text_lf(path: str | Path, text: str) -> None:
    """Write UTF-8 text with LF endings on every OS.

    ``Path.write_text`` translates ``\\n`` to ``os.linesep`` on Windows, which
    makes the same logical file hash differently across platforms. Every file
    the gates or the manifest touch must be written with explicit ``\\n``.
    """
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def parse_iso_datetime(value: str) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def make_idempotency_key(
    tool_name: str,
    tool_version: str,
    paper_uid: str,
    inputs: dict[str, Any] | None = None,
) -> str:
    return sha256_json(
        {
            "tool_name": tool_name,
            "tool_version": tool_version,
            "paper_uid": paper_uid,
            "inputs": inputs or {},
        }
    )


def make_run_id(paper_uid: str, idempotency_key: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    suffix = idempotency_key.split(":", 1)[-1][:8]
    return f"{stamp}-{paper_uid}-{suffix}"


@dataclass
class EvidenceItem:
    source_url: str
    content_hash: str
    fetched_at: str
    media_type: str = "text/html"
    http_status: int = 200
    license_spdx: str = "NOASSERTION"
    license_source: str = ""
    verified_at: str = ""
    evidence_id: str = ""

    def __post_init__(self) -> None:
        if not self.evidence_id:
            digest = sha256_json(
                {"source_url": self.source_url, "content_hash": self.content_hash}
            )
            self.evidence_id = digest.split(":", 1)[-1][:16]


@dataclass
class ToolEnvelope:
    schema_version: str = SCHEMA_VERSION
    tool_name: str = ""
    tool_version: str = ""
    run_id: str = ""
    paper_uid: str = ""
    status: StatusType = "error"
    artifact_hash: str = ""
    idempotency_key: str = ""
    evidence: list[EvidenceItem] = field(default_factory=list)
    payload: dict[str, Any] = field(default_factory=dict)
    blocked_reasons: list[str] = field(default_factory=list)
    verified_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    def validate(self) -> list[str]:
        reasons: list[str] = []
        if self.schema_version != SCHEMA_VERSION:
            reasons.append(
                f"SCHEMA_VERSION_MISMATCH: expected {SCHEMA_VERSION}, got {self.schema_version}"
            )
        if not self.tool_name:
            reasons.append("MISSING_TOOL_NAME")
        if not self.tool_version:
            reasons.append("MISSING_TOOL_VERSION")
        if not PAPER_UID_RE.fullmatch(self.paper_uid):
            reasons.append(f"INVALID_PAPER_UID: {self.paper_uid}")
        if self.status not in STATUS_VALUES:
            reasons.append(f"INVALID_STATUS: {self.status}")
        if not SHA256_RE.fullmatch(self.artifact_hash):
            reasons.append(f"INVALID_ARTIFACT_HASH: {self.artifact_hash}")
        if not SHA256_RE.fullmatch(self.idempotency_key):
            reasons.append(f"INVALID_IDEMPOTENCY_KEY: {self.idempotency_key}")
        if self.status == "blocked" and not self.blocked_reasons:
            reasons.append("BLOCKED_WITHOUT_REASONS")
        if not self.verified_at or parse_iso_datetime(self.verified_at) is None:
            reasons.append("INVALID_VERIFIED_AT")
        for index, item in enumerate(self.evidence):
            if not SHA256_RE.fullmatch(item.content_hash):
                reasons.append(f"INVALID_EVIDENCE_HASH[{index}]: {item.content_hash}")
            if not item.source_url.startswith(("http://", "https://")):
                reasons.append(f"INVALID_SOURCE_URL[{index}]: {item.source_url}")
            if item.http_status != 200:
                reasons.append(f"EVIDENCE_HTTP_STATUS[{index}]: {item.http_status}")
            if not item.license_spdx:
                reasons.append(f"MISSING_LICENSE_SPDX[{index}]")
            if not parse_iso_datetime(item.fetched_at):
                reasons.append(f"INVALID_FETCHED_AT[{index}]: {item.fetched_at}")
            if item.verified_at and not parse_iso_datetime(item.verified_at):
                reasons.append(f"INVALID_EVIDENCE_VERIFIED_AT[{index}]")
        return reasons

    @classmethod
    def build(
        cls,
        *,
        tool_name: str,
        tool_version: str,
        paper_uid: str,
        status: StatusType,
        payload: dict[str, Any] | None = None,
        inputs: dict[str, Any] | None = None,
        evidence: list[EvidenceItem] | None = None,
        artifact_file: str | Path | None = None,
        artifact_bytes: bytes | None = None,
        run_id: str | None = None,
        blocked_reasons: list[str] | None = None,
        verified_at: str | None = None,
    ) -> "ToolEnvelope":
        payload = payload or {}
        if artifact_file is not None:
            artifact_hash = sha256_file(artifact_file)
        elif artifact_bytes is not None:
            artifact_hash = sha256_bytes(artifact_bytes)
        else:
            artifact_hash = sha256_json(payload)
        idempotency_key = make_idempotency_key(
            tool_name, tool_version, paper_uid, inputs
        )
        return cls(
            tool_name=tool_name,
            tool_version=tool_version,
            run_id=run_id or make_run_id(paper_uid, idempotency_key),
            paper_uid=paper_uid,
            status=status,
            artifact_hash=artifact_hash,
            idempotency_key=idempotency_key,
            evidence=evidence or [],
            payload=payload,
            blocked_reasons=blocked_reasons or [],
            verified_at=verified_at or utc_now_iso(),
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ToolEnvelope":
        allowed = {item.name for item in fields(EvidenceItem)}
        evidence_items: list[EvidenceItem] = []
        for raw in data.get("evidence", []) or []:
            filtered = {key: value for key, value in raw.items() if key in allowed}
            evidence_items.append(EvidenceItem(**filtered))
        return cls(
            schema_version=data.get("schema_version", ""),
            tool_name=data.get("tool_name", ""),
            tool_version=data.get("tool_version", ""),
            run_id=data.get("run_id", ""),
            paper_uid=data.get("paper_uid", ""),
            status=data.get("status", "error"),
            artifact_hash=data.get("artifact_hash", ""),
            idempotency_key=data.get("idempotency_key", ""),
            evidence=evidence_items,
            payload=data.get("payload", {}) or {},
            blocked_reasons=data.get("blocked_reasons", []) or [],
            verified_at=data.get("verified_at", ""),
        )


def validate_envelope_dict(data: dict[str, Any]) -> list[str]:
    try:
        return ToolEnvelope.from_dict(data).validate()
    except Exception as exc:  # noqa: BLE001 - gate must report any parse failure
        return [f"ENVELOPE_PARSE_ERROR: {exc}"]
