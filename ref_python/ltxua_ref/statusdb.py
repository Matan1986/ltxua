"""statusdb.py — TSV / YAML-subset reader for latex-tagging-status."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

VALID_STATUSES = {
    "compatible",
    "partially-compatible",
    "currently-incompatible",
    "no-support",
    "unknown",
}


@dataclass
class StatusEntry:
    name: str
    kind: str
    status: str
    note: str


@dataclass
class StatusDB:
    entries: dict[str, StatusEntry]
    source: str


def _unquote(s: str) -> str:
    s = s.strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        return s[1:-1]
    return s


def parse_tsv(content: str) -> dict[str, StatusEntry]:
    db: dict[str, StatusEntry] = {}
    for line in content.splitlines():
        t = line.strip()
        if not t or t.startswith("#"):
            continue
        cols = [c.strip() for c in line.split("\t")]
        name = cols[0] if len(cols) >= 1 else ""
        kind = cols[1] if len(cols) >= 2 and cols[1] else "package"
        status = cols[2] if len(cols) >= 3 and cols[2] else "unknown"
        note = cols[3] if len(cols) >= 4 else ""
        if name and name != "name":
            if status not in VALID_STATUSES:
                status = "unknown"
            db[name] = StatusEntry(name=name, kind=kind, status=status, note=note)
    return db


def parse_yaml_subset(content: str) -> dict[str, StatusEntry]:
    db: dict[str, StatusEntry] = {}
    current: StatusEntry | None = None
    for line in content.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m_top = re.match(r"^([A-Za-z0-9_.-]+):\s*$", line)
        if m_top:
            key = m_top.group(1)
            current = StatusEntry(name=key, kind="package", status="unknown", note="")
            db[key] = current
        elif current is not None:
            m_sub = re.match(r"^\s+([A-Za-z0-9_-]+):\s*(.*)$", line)
            if m_sub:
                k, v = m_sub.group(1), _unquote(m_sub.group(2))
                if k == "status":
                    current.status = v if v in VALID_STATUSES else "unknown"
                elif k in ("kind", "type"):
                    current.kind = v
                elif k in ("note", "comment"):
                    current.note = v
    return db


def load_file(filepath: str) -> tuple[StatusDB | None, str | None]:
    try:
        with open(filepath, "r", encoding="utf-8") as fh:
            content = fh.read()
    except OSError as exc:
        return None, f"Cannot open status DB: {exc}"

    if filepath.endswith((".yaml", ".yml")):
        return StatusDB(entries=parse_yaml_subset(content), source=filepath), None
    return StatusDB(entries=parse_tsv(content), source=filepath), None


def discover_default() -> StatusDB:
    pkg_dir = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.abspath(os.path.join(pkg_dir, "..", ".."))
    candidates = [
        os.path.join(repo_root, "data", "latex-tagging-status-sample.tsv"),
        os.path.join(os.getcwd(), "data", "latex-tagging-status-sample.tsv"),
    ]
    for cand in candidates:
        if os.path.isfile(cand):
            db, _ = load_file(cand)
            if db is not None:
                return db
    return StatusDB(entries={}, source="empty")


def lookup(db: StatusDB | None, name: str) -> StatusEntry | None:
    if db is None:
        return None
    return db.entries.get(name)
