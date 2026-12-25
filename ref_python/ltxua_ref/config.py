"""config.py — CLI options, safe .ltxuarc.json / .ltxuarc.lua loader, and pragma suppression."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any

from . import VERSION

VALID_FORMATS = {"human", "porcelain", "json", "sarif"}
VALID_SEVERITIES = {"error", "warning", "info"}


@dataclass
class CustomGraphicSpec:
    alt_arg: int | None = None
    opt_alt: bool = False
    path_arg: int = 1


@dataclass
class LtxuaConfig:
    custom_graphics: dict[str, CustomGraphicSpec] = field(default_factory=dict)
    custom_tables: set[str] = field(default_factory=set)
    disabled_rules: set[str] = field(default_factory=set)
    severity_overrides: dict[str, str] = field(default_factory=dict)
    strict: bool = False


@dataclass
class CliOptions:
    command: str | None = None
    target: str | None = None
    format: str = "human"
    config: str | None = None
    statusdb: str | None = None
    log: str | None = None
    tags: str | None = None
    verapdf: str | None = None
    strict: bool = False
    help: bool = False
    version: bool = False


def default_config() -> LtxuaConfig:
    return LtxuaConfig()


def _list_to_set(val: Any) -> set[str]:
    out: set[str] = set()
    if isinstance(val, list):
        for item in val:
            if isinstance(item, str) and item.strip():
                out.add(item.strip())
    elif isinstance(val, dict):
        for k, v in val.items():
            if isinstance(k, str) and v:
                out.add(k.strip())
    return out


def normalize_config(raw: Any) -> LtxuaConfig:
    cfg = default_config()
    if not isinstance(raw, dict):
        return cfg

    cg = raw.get("custom_graphics")
    if isinstance(cg, dict):
        for macro, spec in cg.items():
            if isinstance(macro, str) and isinstance(spec, dict):
                clean = macro.lstrip("\\")
                alt_arg = spec.get("alt_arg")
                path_arg = spec.get("path_arg", 1)
                cfg.custom_graphics[clean] = CustomGraphicSpec(
                    alt_arg=int(alt_arg) if alt_arg is not None else None,
                    opt_alt=bool(spec.get("opt_alt", False)),
                    path_arg=int(path_arg) if path_arg is not None else 1,
                )

    cfg.custom_tables = _list_to_set(raw.get("custom_tables"))
    cfg.disabled_rules = _list_to_set(raw.get("disabled_rules"))

    overrides = raw.get("severity_overrides")
    if isinstance(overrides, dict):
        for rule_id, sev in overrides.items():
            if isinstance(rule_id, str) and isinstance(sev, str) and sev in VALID_SEVERITIES:
                cfg.severity_overrides[rule_id] = sev

    if raw.get("strict") is True:
        cfg.strict = True

    return cfg


class _LuaTableParser:
    """Safe, pure-Python recursive-descent parser for static Lua table config files (.ltxuarc.lua)."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.pos = 0
        self.n = len(text)

    def _skip_ws_and_comments(self) -> None:
        while self.pos < self.n:
            ch = self.text[self.pos]
            if ch in " \t\r\n":
                self.pos += 1
            elif self.text.startswith("--", self.pos):
                nl = self.text.find("\n", self.pos)
                self.pos = nl + 1 if nl != -1 else self.n
            else:
                break

    def parse(self) -> Any:
        self._skip_ws_and_comments()
        if self.text.startswith("return", self.pos):
            after = self.pos + 6
            if after == self.n or not (self.text[after].isalnum() or self.text[after] == "_"):
                self.pos = after
        self._skip_ws_and_comments()
        return self._parse_value()

    def _parse_value(self) -> Any:
        self._skip_ws_and_comments()
        if self.pos >= self.n:
            raise ValueError("Unexpected end of Lua config")
        ch = self.text[self.pos]
        if ch == "{":
            return self._parse_table()
        if ch in ('"', "'"):
            return self._parse_string()
        if self.text.startswith("true", self.pos):
            self.pos += 4
            return True
        if self.text.startswith("false", self.pos):
            self.pos += 5
            return False
        if self.text.startswith("nil", self.pos):
            self.pos += 3
            return None
        m = re.match(r"-?\d+(?:\.\d+)?", self.text[self.pos :])
        if m:
            self.pos += len(m.group(0))
            raw = m.group(0)
            return float(raw) if "." in raw else int(raw)
        raise ValueError(f"Unsupported Lua config token at position {self.pos}")

    def _parse_string(self) -> str:
        quote = self.text[self.pos]
        self.pos += 1
        out: list[str] = []
        while self.pos < self.n:
            ch = self.text[self.pos]
            if ch == quote:
                self.pos += 1
                return "".join(out)
            if ch == "\\" and self.pos + 1 < self.n:
                self.pos += 1
                esc = self.text[self.pos]
                mapping = {"n": "\n", "r": "\r", "t": "\t", "\\": "\\", '"': '"', "'": "'"}
                out.append(mapping.get(esc, esc))
                self.pos += 1
            else:
                out.append(ch)
                self.pos += 1
        raise ValueError("Unterminated string in Lua config")

    def _parse_table(self) -> Any:
        self.pos += 1  # skip {
        self._skip_ws_and_comments()
        if self.pos < self.n and self.text[self.pos] == "}":
            self.pos += 1
            return {}

        dict_items: dict[str, Any] = {}
        list_items: list[Any] = []
        has_keys = False

        while self.pos < self.n:
            self._skip_ws_and_comments()
            if self.pos < self.n and self.text[self.pos] == "}":
                self.pos += 1
                break

            if self.text[self.pos] == "[":
                has_keys = True
                self.pos += 1
                self._skip_ws_and_comments()
                key = self._parse_string()
                self._skip_ws_and_comments()
                if self.pos >= self.n or self.text[self.pos] != "]":
                    raise ValueError("Expected ']' in Lua table key")
                self.pos += 1
                self._skip_ws_and_comments()
                if self.pos >= self.n or self.text[self.pos] != "=":
                    raise ValueError("Expected '=' after Lua table key")
                self.pos += 1
                dict_items[key] = self._parse_value()
            else:
                m = re.match(r"([A-Za-z_][A-Za-z0-9_]*)\s*=", self.text[self.pos :])
                if m:
                    has_keys = True
                    key = m.group(1)
                    self.pos += len(m.group(0))
                    dict_items[key] = self._parse_value()
                else:
                    list_items.append(self._parse_value())

            self._skip_ws_and_comments()
            if self.pos < self.n and self.text[self.pos] in ",;":
                self.pos += 1
            elif self.pos < self.n and self.text[self.pos] == "}":
                self.pos += 1
                break
            else:
                raise ValueError(f"Expected ',' or '}}' in Lua table at position {self.pos}")

        return dict_items if has_keys else list_items


def load_config(filepath: str | None) -> tuple[LtxuaConfig | None, str | None]:
    if not filepath:
        return default_config(), None
    try:
        with open(filepath, "r", encoding="utf-8") as fh:
            content = fh.read()
    except OSError as exc:
        return None, f"Cannot open config file: {exc}"

    try:
        if filepath.endswith(".json"):
            raw = json.loads(content)
        else:
            raw = _LuaTableParser(content).parse()
    except Exception as exc:  # noqa: BLE001
        return None, f"Invalid config syntax in {filepath}: {exc}"

    return normalize_config(raw), None


def discover_config(root_file: str | None) -> str | None:
    if not root_file:
        return None
    directory = os.path.dirname(root_file) or "."
    for name in (".ltxuarc.lua", ".ltxuarc.json"):
        candidate = os.path.join(directory, name)
        if os.path.isfile(candidate):
            return candidate
    return None


def is_suppressed(rule_id: str, line: int, pragmas: Any, config: LtxuaConfig | None) -> bool:
    if config and config.disabled_rules:
        if rule_id in config.disabled_rules or "all" in config.disabled_rules:
            return True

    if pragmas is None:
        return False

    line_set = pragmas.disable_line.get(line)
    if line_set and (rule_id in line_set or "all" in line_set):
        return True

    for rng in pragmas.ranges:
        if rng["start_line"] <= line <= rng["end_line"]:
            if rule_id in rng["rules"] or "all" in rng["rules"]:
                return True

    return False


def effective_severity(rule_id: str, default_severity: str, config: LtxuaConfig | None) -> str:
    if config and rule_id in config.severity_overrides:
        return config.severity_overrides[rule_id]
    return default_severity


def parse_cli(argv: list[str]) -> tuple[CliOptions | None, str | None]:
    opts = CliOptions()
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            opts.help = True
        elif a in ("-V", "--version"):
            opts.version = True
        elif a == "--strict":
            opts.strict = True
        elif a == "--porcelain":
            opts.format = "porcelain"
        elif a == "--json":
            opts.format = "json"
        elif a == "--sarif":
            opts.format = "sarif"
        elif a.startswith("--format="):
            opts.format = a[len("--format=") :].strip()
        elif a == "--format" and i + 1 < len(argv):
            i += 1
            opts.format = argv[i].strip()
        elif a.startswith("--config="):
            opts.config = a[len("--config=") :].strip()
        elif a == "--config" and i + 1 < len(argv):
            i += 1
            opts.config = argv[i].strip()
        elif a.startswith("--statusdb="):
            opts.statusdb = a[len("--statusdb=") :].strip()
        elif a == "--statusdb" and i + 1 < len(argv):
            i += 1
            opts.statusdb = argv[i].strip()
        elif a.startswith("--log="):
            opts.log = a[len("--log=") :].strip()
        elif a == "--log" and i + 1 < len(argv):
            i += 1
            opts.log = argv[i].strip()
        elif a.startswith("--tags="):
            opts.tags = a[len("--tags=") :].strip()
        elif a == "--tags" and i + 1 < len(argv):
            i += 1
            opts.tags = argv[i].strip()
        elif a.startswith("--verapdf="):
            opts.verapdf = a[len("--verapdf=") :].strip()
        elif a == "--verapdf" and i + 1 < len(argv):
            i += 1
            opts.verapdf = argv[i].strip()
        elif a.startswith("-"):
            return None, f"Unknown option: {a}"
        else:
            if opts.command is None and a in ("check", "audit"):
                opts.command = a
            elif opts.target is None:
                opts.target = a
            else:
                return None, f"Unexpected positional argument: {a}"
        i += 1

    if opts.format not in VALID_FORMATS:
        return None, f"Invalid --format value: {opts.format}"

    return opts, None


__all__ = [
    "VERSION",
    "VALID_FORMATS",
    "VALID_SEVERITIES",
    "CustomGraphicSpec",
    "LtxuaConfig",
    "CliOptions",
    "default_config",
    "normalize_config",
    "load_config",
    "discover_config",
    "is_suppressed",
    "effective_severity",
    "parse_cli",
]
