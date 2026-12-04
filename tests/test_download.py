"""Unit tests for download verification helpers (no network)."""

from __future__ import annotations

import hashlib
import zipfile

import pytest

from src.ingestion.download import check_readable, safe_extract, sha256_file
from src.utils.config import load_yaml


def test_sha256_matches_hashlib(tmp_path):
    p = tmp_path / "a.bin"
    data = b"geomine" * 1000
    p.write_bytes(data)
    assert sha256_file(p) == hashlib.sha256(data).hexdigest()


def test_corrupt_zip_is_not_readable(tmp_path):
    p = tmp_path / "bad.zip"
    p.write_bytes(b"not a zip")
    ok, detail = check_readable(p)
    assert not ok and "BadZipFile" in detail


def test_pdf_header_check(tmp_path):
    good, bad = tmp_path / "g.pdf", tmp_path / "b.pdf"
    good.write_bytes(b"%PDF-1.7\n...")
    bad.write_bytes(b"<html>error page</html>")
    assert check_readable(good)[0] is True
    assert check_readable(bad)[0] is False


def test_safe_extract_rejects_path_traversal(tmp_path):
    z = tmp_path / "evil.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("../escape.txt", "x")
    with pytest.raises(RuntimeError, match="unsafe"):
        safe_extract(z, tmp_path / "out")
    assert not (tmp_path / "escape.txt").exists()


def test_data_sources_config_has_only_brief_urls():
    """Guard against guessed URLs: GA cloudfront host and catalogue ids 130587/149917 only."""
    cfg = load_yaml("data_sources")
    for key, spec in cfg["sources"].items():
        assert spec["url"].startswith("https://d28rz98at9flks.cloudfront.net/"), key
        assert f"/{spec['ga_catalogue_id']}/" in spec["url"], key
        assert spec["ga_catalogue_id"] in (130587, 149917), key
