"""lexer.py — Verbatim/comment/expl3-safe LaTeX tokenizer and key-value parser."""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, field
from typing import Any

from .config import LtxuaConfig

VERBATIM_ENVS = {
    "verbatim",
    "verbatim*",
    "Verbatim",
    "Verbatim*",
    "lstlisting",
    "minted",
    "comment",
    "filecontents",
    "filecontents*",
    "luacode",
    "luacode*",
}

MATH_ENVS = {
    "equation",
    "equation*",
    "align",
    "align*",
    "gather",
    "gather*",
    "multline",
    "multline*",
    "flalign",
    "flalign*",
    "eqnarray",
    "eqnarray*",
    "math",
    "displaymath",
}

OPAQUE_COMMANDS: dict[str, tuple[int, int]] = {
    "DocumentMetadata": (0, 1),
    "documentclass": (1, 1),
    "usepackage": (1, 1),
    "RequirePackage": (1, 1),
    "includegraphics": (1, 1),
    "hypersetup": (0, 1),
    "tagpdfsetup": (0, 1),
    "tagstructbegin": (0, 1),
    "tagmcbegin": (0, 1),
    "input": (0, 1),
    "include": (0, 1),
    "subfile": (0, 1),
    "import": (0, 2),
    "subimport": (0, 2),
    "href": (0, 2),
    "url": (0, 1),
    "label": (0, 1),
    "ref": (0, 1),
    "cite": (1, 1),
    "textcolor": (1, 2),
    "color": (1, 1),
    "pdfcatalog": (0, 1),
    "special": (0, 1),
    "pdfliteral": (0, 1),
}

CONTAINER_COMMANDS: dict[str, tuple[int, int, str]] = {
    "part": (1, 1, "heading"),
    "part*": (0, 1, "heading"),
    "chapter": (1, 1, "heading"),
    "chapter*": (0, 1, "heading"),
    "section": (1, 1, "heading"),
    "section*": (0, 1, "heading"),
    "subsection": (1, 1, "heading"),
    "subsection*": (0, 1, "heading"),
    "subsubsection": (1, 1, "heading"),
    "subsubsection*": (0, 1, "heading"),
    "paragraph": (1, 1, "heading"),
    "paragraph*": (0, 1, "heading"),
    "subparagraph": (1, 1, "heading"),
    "subparagraph*": (0, 1, "heading"),
    "title": (1, 1, "title"),
    "author": (0, 1, "author"),
    "caption": (1, 1, "caption"),
    "captionof": (1, 2, "caption"),
    "emph": (0, 1, "emphasis"),
    "textbf": (0, 1, "emphasis"),
    "textit": (0, 1, "emphasis"),
    "underline": (0, 1, "emphasis"),
    "multicolumn": (0, 3, "cell"),
    "multirow": (0, 3, "cell"),
}

ZERO_ARG_COMMANDS = {
    "noindent",
    "par",
    "maketitle",
    "tagstructend",
    "tagmcend",
    "tagpdfparaOn",
    "tagpdfparaOff",
    "ExplSyntaxOn",
    "ExplSyntaxOff",
    "hline",
    "toprule",
    "midrule",
    "bottomrule",
}


@dataclass
class Pragmas:
    disable_line: dict[int, set[str]] = field(default_factory=dict)
    ranges: list[dict[str, Any]] = field(default_factory=list)
    tex_program: str | None = None


@dataclass
class CommandRecord:
    file: str
    name: str
    line: int
    col: int
    end_line: int
    opt_args: list[str]
    args: list[str]
    env_stack: list[dict[str, Any]]
    in_author_or_title: bool
    in_semantic_emphasis: bool
    raw_line: str


@dataclass
class EnvRecord:
    file: str
    name: str
    line: int
    col: int
    end_line: int
    end_col: int
    opt_args: list[str]
    args: list[str]
    parent_envs: list[str]
    in_author_or_title: bool


@dataclass
class TokenizedDoc:
    filename: str
    lines: list[str]
    pragmas: Pragmas
    commands: list[CommandRecord] = field(default_factory=list)
    environments: list[EnvRecord] = field(default_factory=list)
    dollar_display_math: list[dict[str, Any]] = field(default_factory=list)
    has_math: bool = False
    pseudo_headings: list[dict[str, Any]] = field(default_factory=list)


def _is_escaped(text: str, pos: int) -> bool:
    bs = 0
    i = pos - 1
    while i >= 0 and text[i] == "\\":
        bs += 1
        i -= 1
    return (bs % 2) == 1


def _build_line_offsets(text: str) -> list[int]:
    offsets = [0]
    pos = 0
    while True:
        nl = text.find("\n", pos)
        if nl == -1:
            break
        offsets.append(nl + 1)
        pos = nl + 1
    return offsets


def _offset_to_line_col(offsets: list[int], pos: int) -> tuple[int, int]:
    idx = bisect.bisect_right(offsets, pos) - 1
    if idx < 0:
        idx = 0
    return idx + 1, (pos - offsets[idx]) + 1


def _strip_outer_braces(s: str) -> str:
    s = s.strip()
    if len(s) >= 2 and s[0] == "{" and s[-1] == "}":
        depth = 0
        i = 0
        n = len(s)
        wraps = True
        while i < n:
            ch = s[i]
            if ch == "\\":
                i += 2
            else:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0 and i < n - 1:
                        wraps = False
                        break
                i += 1
        if wraps and depth == 0:
            return s[1:-1]
    return s


def parse_keyval(raw: str | None) -> dict[str, Any]:
    result: dict[str, Any] = {}
    if not raw:
        return result

    entries: list[str] = []
    buf: list[str] = []
    depth = 0
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch == "\\" and i + 1 < n:
            buf.append(raw[i : i + 2])
            i += 2
        elif ch == "%":
            nl = raw.find("\n", i)
            if nl != -1:
                i = nl + 1
            else:
                break
        elif ch == "{":
            depth += 1
            buf.append(ch)
            i += 1
        elif ch == "}":
            if depth > 0:
                depth -= 1
            buf.append(ch)
            i += 1
        elif ch == "," and depth == 0:
            entries.append("".join(buf))
            buf = []
            i += 1
        else:
            buf.append(ch)
            i += 1
    if buf:
        entries.append("".join(buf))

    for item in entries:
        t = item.strip()
        if not t:
            continue
        if "=" in t:
            k, v = t.split("=", 1)
            k = k.strip()
            v = _strip_outer_braces(v)
            if k:
                result[k] = v
        else:
            result[t] = True

    return result


def _skip_ws_and_comments(text: str, pos: int) -> int:
    n = len(text)
    while pos < n:
        ch = text[pos]
        if ch in " \t\r\n":
            pos += 1
        elif ch == "%" and not _is_escaped(text, pos):
            nl = text.find("\n", pos)
            pos = nl + 1 if nl != -1 else n
        else:
            break
    return pos


def _scan_braced(text: str, pos: int) -> tuple[str | None, int]:
    n = len(text)
    if pos >= n or text[pos] != "{":
        return None, pos
    depth = 1
    i = pos + 1
    while i < n and depth > 0:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            i += 2
        elif ch == "%" and not _is_escaped(text, i):
            nl = text.find("\n", i)
            i = nl + 1 if nl != -1 else n
        elif ch == "{":
            depth += 1
            i += 1
        elif ch == "}":
            depth -= 1
            i += 1
        else:
            i += 1
    if depth == 0:
        return text[pos + 1 : i - 1], i
    return text[pos + 1 :], n


def _scan_bracketed(text: str, pos: int) -> tuple[str | None, int]:
    n = len(text)
    if pos >= n or text[pos] != "[":
        return None, pos
    brace_depth = 0
    i = pos + 1
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            i += 2
        elif ch == "%" and not _is_escaped(text, i):
            nl = text.find("\n", i)
            i = nl + 1 if nl != -1 else n
        elif ch == "{":
            brace_depth += 1
            i += 1
        elif ch == "}":
            if brace_depth > 0:
                brace_depth -= 1
            i += 1
        elif ch == "]" and brace_depth == 0:
            return text[pos + 1 : i], i + 1
        else:
            i += 1
    return text[pos + 1 :], n


def _parse_rule_list(raw: str) -> set[str]:
    return {tok for tok in re.split(r"[,\s]+", raw.strip()) if tok}


def _parse_pragmas(lines: list[str]) -> Pragmas:
    pragmas = Pragmas()
    active_ranges: list[dict[str, Any]] = []
    pending_next_line: set[str] | None = None

    for idx, line in enumerate(lines, start=1):
        m_prog = re.match(r"^\s*%\s*!TeX\s+program\s*=\s*([A-Za-z0-9_-]+)", line, re.IGNORECASE)
        if m_prog and pragmas.tex_program is None:
            pragmas.tex_program = m_prog.group(1).lower()

        comment_pos = None
        for pos, ch in enumerate(line):
            if ch == "%" and not _is_escaped(line, pos):
                comment_pos = pos
                break

        code_part = line[:comment_pos].strip() if comment_pos is not None else line.strip()
        comment_part = line[comment_pos + 1 :].strip() if comment_pos is not None else None

        if pending_next_line and code_part:
            pragmas.disable_line.setdefault(idx, set()).update(pending_next_line)
            pending_next_line = None

        if comment_part is not None:
            m_next = re.match(r"^ltxua:\s*disable-next-line\s*=\s*(.+)$", comment_part)
            m_dis = re.match(r"^ltxua:\s*disable\s*=\s*(.+)$", comment_part)
            m_en = re.match(r"^ltxua:\s*enable\s*=\s*(.+)$", comment_part)

            if m_next:
                pending_next_line = (pending_next_line or set()) | _parse_rule_list(m_next.group(1))
            elif m_dis:
                rset = _parse_rule_list(m_dis.group(1))
                if code_part:
                    pragmas.disable_line.setdefault(idx, set()).update(rset)
                else:
                    active_ranges.append({"start_line": idx, "end_line": len(lines), "rules": rset})
            elif m_en:
                eset = _parse_rule_list(m_en.group(1))
                for rng in active_ranges:
                    if rng["end_line"] == len(lines):
                        if "all" in eset or (rng["rules"] & eset):
                            rng["end_line"] = idx

    pragmas.ranges = active_ranges
    return pragmas


def tokenize(text: str, filename: str = "<memory>", config: LtxuaConfig | None = None) -> TokenizedDoc:
    lines = [ln.rstrip("\r") for ln in text.split("\n")]
    if not lines:
        lines = [""]
    offsets = _build_line_offsets(text)
    pragmas = _parse_pragmas(lines)
    custom_graphics = config.custom_graphics if config else {}

    doc = TokenizedDoc(filename=filename, lines=lines, pragmas=pragmas)

    env_stack: list[EnvRecord] = []
    group_stack: list[str] = []
    pending_group_tag: str | None = None
    in_expl3 = False
    skip_lines: set[int] = set()

    pos = 0
    n = len(text)
    cmd_name_re = re.compile(r"\\([A-Za-z@]+\*?)")

    while pos < n:
        ch = text[pos]

        if ch == "%" and not _is_escaped(text, pos):
            nl = text.find("\n", pos)
            pos = nl + 1 if nl != -1 else n

        elif ch == "{":
            group_stack.append(pending_group_tag or "group")
            pending_group_tag = None
            pos += 1

        elif ch == "}":
            if group_stack:
                group_stack.pop()
            pending_group_tag = None
            pos += 1

        elif ch == "$" and not _is_escaped(text, pos):
            if in_expl3:
                pos += 1
            elif text.startswith("$$", pos):
                line, col = _offset_to_line_col(offsets, pos)
                doc.dollar_display_math.append({"file": filename, "line": line, "col": col})
                doc.has_math = True
                close_pos = text.find("$$", pos + 2)
                pos = close_pos + 2 if close_pos != -1 else pos + 2
            else:
                doc.has_math = True
                i = pos + 1
                while i < n:
                    c = text[i]
                    if c == "\\" and i + 1 < n:
                        i += 2
                    elif c == "%" and not _is_escaped(text, i):
                        nl = text.find("\n", i)
                        i = nl + 1 if nl != -1 else n
                    elif c == "$":
                        i += 1
                        break
                    else:
                        i += 1
                pos = i

        elif ch == "\\":
            pending_group_tag = None
            cmd_start = pos
            line, col = _offset_to_line_col(offsets, cmd_start)
            next_ch = text[pos + 1] if pos + 1 < n else ""

            if next_ch in ("[", "("):
                if not in_expl3:
                    doc.has_math = True
                pos += 2
            elif next_ch in ("]", ")"):
                pos += 2
            elif next_ch and (next_ch.isalpha() or next_ch == "@"):
                m = cmd_name_re.match(text, pos)
                assert m is not None
                name = m.group(1)
                pos = m.end()

                if name == "ExplSyntaxOn":
                    in_expl3 = True
                    skip_lines.add(line)
                elif name == "ExplSyntaxOff":
                    in_expl3 = False
                    skip_lines.add(line)
                elif in_expl3:
                    skip_lines.add(line)
                elif name in ("verb", "verb*"):
                    if pos < n and text[pos] != "\n":
                        delim = text[pos]
                        close_pos = text.find(delim, pos + 1)
                        pos = close_pos + 1 if close_pos != -1 else pos + 1
                elif name in ("lstinline", "mintinline"):
                    p = _skip_ws_and_comments(text, pos)
                    if p < n and text[p] == "[":
                        _, p = _scan_bracketed(text, p)
                        p = _skip_ws_and_comments(text, p)
                    if name == "mintinline" and p < n and text[p] == "{":
                        _, p = _scan_braced(text, p)
                        p = _skip_ws_and_comments(text, p)
                    if p < n and text[p] == "{":
                        _, pos = _scan_braced(text, p)
                    elif p < n and text[p] != "\n":
                        delim = text[p]
                        close_pos = text.find(delim, p + 1)
                        pos = close_pos + 1 if close_pos != -1 else p + 1
                    else:
                        pos = p
                elif name == "begin":
                    p = _skip_ws_and_comments(text, pos)
                    env_name, np = _scan_braced(text, p)
                    if env_name is not None:
                        env_name = env_name.strip()
                        pos = np
                        if env_name in VERBATIM_ENVS:
                            end_pat = f"\\end{{{env_name}}}"
                            end_pos = text.find(end_pat, pos)
                            end_line = len(lines)
                            if end_pos != -1:
                                end_line, _ = _offset_to_line_col(offsets, end_pos)
                                pos = end_pos + len(end_pat)
                            else:
                                pos = n
                            for ln in range(line, end_line + 1):
                                skip_lines.add(ln)
                        else:
                            opt_args: list[str] = []
                            mand_args: list[str] = []
                            ap = _skip_ws_and_comments(text, pos)
                            if ap < n and text[ap] == "[":
                                ov, ap2 = _scan_bracketed(text, ap)
                                if ov is not None:
                                    opt_args.append(ov)
                                    ap = ap2
                            if env_name in ("tabular", "tabular*", "tabularx", "longtable", "tabulary"):
                                max_m = 2 if env_name in ("tabular*", "tabularx", "tabulary") else 1
                                for _ in range(max_m):
                                    mp = _skip_ws_and_comments(text, ap)
                                    if mp < n and text[mp] == "{":
                                        mv, mp2 = _scan_braced(text, mp)
                                        if mv is not None:
                                            mand_args.append(mv)
                                            ap = mp2
                                    else:
                                        break
                            pos = ap

                            if env_name in MATH_ENVS:
                                doc.has_math = True

                            env_rec = EnvRecord(
                                file=filename,
                                name=env_name,
                                line=line,
                                col=col,
                                end_line=len(lines),
                                end_col=1,
                                opt_args=opt_args,
                                args=mand_args,
                                parent_envs=[e.name for e in env_stack],
                                in_author_or_title=(
                                    "author" in group_stack
                                    or "title" in group_stack
                                    or any(e.name == "titlepage" for e in env_stack)
                                ),
                            )
                            env_stack.append(env_rec)
                            doc.environments.append(env_rec)
                elif name == "end":
                    p = _skip_ws_and_comments(text, pos)
                    env_name, np = _scan_braced(text, p)
                    if env_name is not None:
                        env_name = env_name.strip()
                        pos = np
                        for idx in range(len(env_stack) - 1, -1, -1):
                            if env_stack[idx].name == env_name:
                                env_stack[idx].end_line = line
                                env_stack[idx].end_col = col
                                env_stack.pop(idx)
                                break
                else:
                    custom_spec = custom_graphics.get(name)
                    opaque_spec = OPAQUE_COMMANDS.get(name)
                    container_spec = CONTAINER_COMMANDS.get(name)

                    opt_args = []
                    mand_args = []
                    scan_pos = pos

                    if name not in ZERO_ARG_COMMANDS:
                        if custom_spec is not None:
                            max_opt = 1
                            max_mand = max(custom_spec.alt_arg or 1, custom_spec.path_arg or 1, 2)
                        elif opaque_spec is not None:
                            max_opt, max_mand = opaque_spec
                        elif container_spec is not None:
                            max_opt, max_mand, _ = container_spec
                        else:
                            max_opt, max_mand = 1, 1

                        for _ in range(max_opt):
                            p = _skip_ws_and_comments(text, scan_pos)
                            if p < n and text[p] == "[":
                                ov, np = _scan_bracketed(text, p)
                                if ov is not None:
                                    opt_args.append(ov)
                                    scan_pos = np
                            else:
                                break

                        for _ in range(max_mand):
                            p = _skip_ws_and_comments(text, scan_pos)
                            if p < n and text[p] == "{":
                                mv, np = _scan_braced(text, p)
                                if mv is not None:
                                    mand_args.append(mv)
                                    scan_pos = np
                            else:
                                break

                    end_line, _ = _offset_to_line_col(offsets, max(cmd_start, scan_pos - 1))
                    doc.commands.append(
                        CommandRecord(
                            file=filename,
                            name=name,
                            line=line,
                            col=col,
                            end_line=end_line,
                            opt_args=opt_args,
                            args=mand_args,
                            env_stack=[{"name": e.name, "line": e.line, "col": e.col} for e in env_stack],
                            in_author_or_title=(
                                "author" in group_stack
                                or "title" in group_stack
                                or any(e.name == "titlepage" for e in env_stack)
                            ),
                            in_semantic_emphasis=(
                                "emphasis" in group_stack
                                or "heading" in group_stack
                                or "caption" in group_stack
                            ),
                            raw_line=lines[line - 1] if 1 <= line <= len(lines) else "",
                        )
                    )

                    if opaque_spec is not None or custom_spec is not None:
                        pos = scan_pos
                    elif container_spec is not None:
                        p = _skip_ws_and_comments(text, pos)
                        if container_spec[0] > 0 and p < n and text[p] == "[":
                            _, pos = _scan_bracketed(text, p)
                        pending_group_tag = container_spec[2]
            else:
                pos += 2
        else:
            if in_expl3:
                ln, _ = _offset_to_line_col(offsets, pos)
                skip_lines.add(ln)
            pos += 1

    # Detect standalone visual pseudo-headings (UA-STR-005)
    for idx, raw in enumerate(lines, start=1):
        if idx in skip_lines:
            continue
        stripped = re.sub(r"(?<!\\)%.*$", "", raw).strip()
        if (
            stripped.startswith("\\noindent")
            and "\\section" not in stripped
            and "\\subsection" not in stripped
            and "\\chapter" not in stripped
            and "\\paragraph" not in stripped
        ):
            has_bold = ("\\textbf" in stripped) or ("\\bfseries" in stripped)
            has_size = bool(re.search(r"\\(?:[Ll]arge|LARGE|[Hh]uge)\b", stripped))
            if has_bold and has_size:
                col = raw.find("\\noindent") + 1
                doc.pseudo_headings.append({"file": filename, "line": idx, "col": max(1, col), "text": stripped})

    return doc
