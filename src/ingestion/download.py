"""Scripted download + verification of GA source files (CLAUDE.md §4, §16 Phase 1).

For each entry in ``configs/data_sources.yaml`` we record: HTTP status, bytes, SHA-256,
whether it matches the pinned checksum (if pinned), and a format-level readability check.
Nothing is silently skipped: every failure is logged and written to the manifest.
"""

from __future__ import annotations

import hashlib
import logging
import zipfile
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import requests

log = logging.getLogger(__name__)

CHUNK = 1 << 20


@dataclass
class DownloadResult:
    key: str
    url: str
    dest: str
    role: str
    http_status: int | None = None
    content_length_header: int | None = None
    bytes: int | None = None
    sha256: str | None = None
    pinned_sha256: str | None = None
    checksum_status: str = "not_pinned"  # not_pinned | match | MISMATCH
    readable: bool = False
    readability_detail: str = ""
    downloaded_at_utc: str | None = None
    reused_existing: bool = False
    status: str = "not_run"  # ok | failed
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def sha256_file(path: Path) -> str:
    """Return the hex SHA-256 of a file, streamed."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def check_readable(path: Path) -> tuple[bool, str]:
    """Format-level readability check (zip integrity, xlsx opens, pdf header)."""
    suffix = path.suffix.lower()
    try:
        if suffix == ".zip":
            with zipfile.ZipFile(path) as zf:
                bad = zf.testzip()
                if bad is not None:
                    return False, f"corrupt member: {bad}"
                return True, f"zip ok, {len(zf.namelist())} members"
        if suffix == ".xlsx":
            import openpyxl

            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            sheets = wb.sheetnames
            wb.close()
            return True, f"xlsx ok, sheets={sheets}"
        if suffix == ".pdf":
            with path.open("rb") as fh:
                head = fh.read(5)
            return (head == b"%PDF-"), f"pdf header={head!r}"
        return path.stat().st_size > 0, "non-empty"
    except Exception as exc:  # readability is a check, never a crash
        return False, f"{type(exc).__name__}: {exc}"


def download_one(key: str, spec: dict, root: Path, force: bool = False, timeout: int = 120) -> DownloadResult:
    """Download (or reuse) one source file and verify it."""
    dest = root / spec["dest"]
    res = DownloadResult(
        key=key,
        url=spec["url"],
        dest=spec["dest"],
        role=spec.get("role", ""),
        pinned_sha256=spec.get("sha256"),
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        if dest.exists() and not force:
            res.reused_existing = True
            log.info("[%s] reusing existing %s", key, dest)
            # Still confirm the URL answers 200 so provenance is current.
            head = requests.head(spec["url"], timeout=timeout, allow_redirects=True)
            res.http_status = head.status_code
            cl = head.headers.get("Content-Length")
            res.content_length_header = int(cl) if cl else None
        else:
            log.info("[%s] GET %s", key, spec["url"])
            tmp = dest.with_suffix(dest.suffix + ".part")
            with requests.get(spec["url"], stream=True, timeout=timeout) as r:
                res.http_status = r.status_code
                cl = r.headers.get("Content-Length")
                res.content_length_header = int(cl) if cl else None
                if r.status_code != 200:
                    raise RuntimeError(f"HTTP {r.status_code}")
                with tmp.open("wb") as fh:
                    for chunk in r.iter_content(CHUNK):
                        fh.write(chunk)
            tmp.replace(dest)
            res.downloaded_at_utc = datetime.now(UTC).isoformat(timespec="seconds")

        res.bytes = dest.stat().st_size
        if res.content_length_header is not None and res.content_length_header != res.bytes:
            res.errors.append(f"size mismatch: header={res.content_length_header} file={res.bytes}")
        res.sha256 = sha256_file(dest)
        if res.pinned_sha256:
            res.checksum_status = "match" if res.pinned_sha256 == res.sha256 else "MISMATCH"
            if res.checksum_status == "MISMATCH":
                res.errors.append("sha256 does not match pinned value in configs/data_sources.yaml")
        res.readable, res.readability_detail = check_readable(dest)
        if not res.readable:
            res.errors.append(f"not readable: {res.readability_detail}")
        if res.http_status != 200:
            res.errors.append(f"HTTP status {res.http_status}")
    except Exception as exc:
        res.errors.append(f"{type(exc).__name__}: {exc}")

    res.status = "ok" if not res.errors else "failed"
    (log.info if res.status == "ok" else log.error)("[%s] %s %s", key, res.status, res.errors or "")
    return res


def safe_extract(zip_path: Path, out_dir: Path) -> list[str]:
    """Extract a zip, refusing members that would escape ``out_dir``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    root = out_dir.resolve()
    with zipfile.ZipFile(zip_path) as zf:
        for m in zf.infolist():
            target = (out_dir / m.filename).resolve()
            if root not in target.parents and target != root:
                raise RuntimeError(f"unsafe zip member path: {m.filename}")
        zf.extractall(out_dir)
        return zf.namelist()
