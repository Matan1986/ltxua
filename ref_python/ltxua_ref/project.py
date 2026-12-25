"""project.py — Cycle-safe multi-file LaTeX project resolver."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

from .config import LtxuaConfig
from .lexer import CommandRecord, EnvRecord, TokenizedDoc, tokenize


@dataclass
class Project:
    root: str
    root_dir: str
    files: list[str] = field(default_factory=list)
    docs_by_file: dict[str, TokenizedDoc] = field(default_factory=dict)
    commands: list[CommandRecord] = field(default_factory=list)
    environments: list[EnvRecord] = field(default_factory=list)
    dollar_display_math: list[dict[str, Any]] = field(default_factory=list)
    pseudo_headings: list[dict[str, Any]] = field(default_factory=list)
    has_math: bool = False
    tex_program: str | None = None
    missing_includes: list[dict[str, Any]] = field(default_factory=list)


def normalize_path(path: str) -> str:
    return os.path.normpath(path).replace("\\", "/")


def _resolve_tex_target(root_dir: str, cur_dir: str, target: str, sub_dir: str | None) -> str | None:
    target = target.strip()
    if not target:
        return None

    has_ext = bool(os.path.splitext(target)[1])
    with_ext = [target] if has_ext else [f"{target}.tex", target]

    candidates: list[str] = []
    if sub_dir:
        sub_dir = sub_dir.strip()
        for t in with_ext:
            candidates.append(os.path.join(cur_dir, sub_dir, t))
            candidates.append(os.path.join(root_dir, sub_dir, t))

    for t in with_ext:
        candidates.append(os.path.join(root_dir, t))
        candidates.append(os.path.join(cur_dir, t))

    for cand in candidates:
        if os.path.isfile(cand):
            return normalize_path(cand)
    return None


def load_project(root_path: str, config: LtxuaConfig | None = None) -> tuple[Project | None, str | None]:
    if not os.path.isfile(root_path):
        return None, f"File not found: {root_path}"

    root_norm = normalize_path(root_path)
    root_dir = normalize_path(os.path.dirname(root_norm) or ".")
    project = Project(root=root_norm, root_dir=root_dir)

    visited: set[str] = set()
    active: set[str] = set()

    def visit(filepath: str) -> None:
        norm = normalize_path(filepath)
        canon = os.path.abspath(filepath).lower()
        if canon in active or canon in visited:
            return
        active.add(canon)
        visited.add(canon)

        try:
            with open(filepath, "r", encoding="utf-8") as fh:
                content = fh.read()
        except OSError:
            active.discard(canon)
            return

        doc = tokenize(content, norm, config)
        project.files.append(norm)
        project.docs_by_file[norm] = doc
        if doc.has_math:
            project.has_math = True
        if doc.pragmas.tex_program and project.tex_program is None:
            project.tex_program = doc.pragmas.tex_program

        project.dollar_display_math.extend(doc.dollar_display_math)
        project.pseudo_headings.extend(doc.pseudo_headings)
        project.environments.extend(doc.environments)

        cur_dir = normalize_path(os.path.dirname(norm) or ".")
        for cmd in doc.commands:
            project.commands.append(cmd)
            if cmd.name in ("input", "include", "subfile"):
                arg = cmd.args[0] if cmd.args else ""
                if arg:
                    resolved = _resolve_tex_target(root_dir, cur_dir, arg, None)
                    if resolved:
                        visit(resolved)
                    else:
                        project.missing_includes.append({"file": norm, "line": cmd.line, "target": arg})
            elif cmd.name in ("import", "subimport"):
                dir_arg = cmd.args[0] if len(cmd.args) >= 1 else ""
                file_arg = cmd.args[1] if len(cmd.args) >= 2 else ""
                if file_arg:
                    resolved = _resolve_tex_target(root_dir, cur_dir, file_arg, dir_arg)
                    if resolved:
                        visit(resolved)
                    else:
                        project.missing_includes.append(
                            {"file": norm, "line": cmd.line, "target": f"{dir_arg}{file_arg}"}
                        )

        active.discard(canon)

    visit(root_norm)
    return project, None
