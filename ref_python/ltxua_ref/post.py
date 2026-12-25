"""post.py — Mode 2 post-compile correlator (.log, show-pdf-tags XML, veraPDF JSON)."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from typing import Any

from .config import CliOptions, LtxuaConfig, effective_severity, is_suppressed
from .project import Project

RULE_CATALOG: dict[str, dict[str, str]] = {
    "UA-POST-001": {
        "id": "UA-POST-001", "family": "POST", "severity": "error",
        "title": "Post-compile .log tagpdf / socket structure error",
        "reference": "LaTeX tagpdf / pdfmanagement (.log)",
        "hint": "Inspect the flagged tagpdf/socket error and close open structure/MC groups or update incompatible macros.",
    },
    "UA-POST-002": {
        "id": "UA-POST-002", "family": "POST", "severity": "warning",
        "title": "Post-compile .log luamml or Unicode mapping warning",
        "reference": "LaTeX luamml / Unicode ActualText (.log)",
        "hint": "Provide explicit ActualText/alt or adjust math/font setup for clean LuaLaTeX Unicode mapping.",
    },
    "UA-POST-003": {
        "id": "UA-POST-003", "family": "POST", "severity": "error",
        "title": "Compiled PDF structure tree Figure/Table/Formula accessibility defect",
        "reference": "ISO 14289-2 §8.2.5.26 / §8.2.5.20 (show-pdf-tags XML)",
        "hint": "Add alt={...} on figures, header-rows on tables, or MathML-SE/ActualText on formulas.",
    },
    "UA-POST-004": {
        "id": "UA-POST-004", "family": "POST", "severity": "error",
        "title": "Compiled PDF structure tree heading skip or missing root Lang/Title",
        "reference": "ISO 14289-2 §8.2.5.12 / §8.2.5.14 / §8.8 (show-pdf-tags XML)",
        "hint": "Fix skipped heading levels or set lang=... and pdftitle={...} in \\DocumentMetadata / \\hypersetup.",
    },
    "UA-POST-005": {
        "id": "UA-POST-005", "family": "POST", "severity": "error",
        "title": "veraPDF ISO 14289-2:2024 validation failure mapped to LaTeX",
        "reference": "ISO 14289-2:2024 (veraPDF JSON)",
        "hint": "Follow the mapped LaTeX-native remediation hint and re-validate compiled PDF.",
    },
}

VERAPDF_CLAUSE_MAP: dict[str, dict[str, str]] = {
    "8.2.5.26": {"kind": "figure_or_table", "hint": "Ensure Figures have alt={...} (or artifact) and Tables define header rows (table/header-rows={1})."},
    "8.2.5.12": {"kind": "heading", "hint": "Maintain strict sequential heading hierarchy (\\section -> \\subsection -> \\subsubsection) without skips."},
    "8.2.5.14": {"kind": "document", "hint": "Set a valid BCP-47 language in \\DocumentMetadata{lang=en-US}."},
    "8.2.5.20": {"kind": "formula", "hint": "Enable tagging-setup={math/setup=mathml-SE} under LuaLaTeX or provide alt/ActualText on formulas."},
    "8.8":      {"kind": "document", "hint": "Set document title via \\title{...} and \\hypersetup{pdftitle={...}, pdfdisplaydoctitle=true}."},
    "8.2.1":    {"kind": "document", "hint": "Declare \\DocumentMetadata{pdfversion=2.0, pdfstandard=ua-2, tagging=on} before \\documentclass."},
    "8.2.2":    {"kind": "document", "hint": "Ensure all non-decorative content is tagged and decorative rules/headers are marked as artifacts."},
    "8.2.3":    {"kind": "document", "hint": "Avoid raw \\pdfliteral/\\special content outside tagged MC or artifact containers."},
    "8.2.4":    {"kind": "document", "hint": "Check structure tree role mappings and avoid incompatible packages overriding LaTeX sockets."},
    "8.2.5.1":  {"kind": "document", "hint": "Verify root <Document> structure element exists via \\DocumentMetadata{tagging=on}."},
    "8.2.5.2":  {"kind": "document", "hint": "Verify standard PDF 2.0 namespace usage via updated TeX Live pdfmanagement/tagpdf."},
    "8.2.5.7":  {"kind": "table", "hint": "Ensure table rows (<TR>) and header cells (<TH>) follow valid PDF 2.0 table nesting."},
    "8.2.5.8":  {"kind": "document", "hint": "Use standard LaTeX list environments (itemize/enumerate/description) compatible with tagging."},
    "8.2.5.11": {"kind": "document", "hint": "Check caption placement inside figure/table environments for valid <Caption> structure."},
    "8.2.5.13": {"kind": "document", "hint": "Ensure footnotes/endnotes use tagging-compatible note structures."},
    "8.2.5.16": {"kind": "document", "hint": "Check Table of Contents generation with a tagging-compatible class/package."},
    "8.2.5.21": {"kind": "document", "hint": "Ensure block quotations use standard LaTeX quote/quotation environments."},
    "8.2.5.25": {"kind": "figure", "hint": "Provide alt={...} on \\includegraphics or wrap vector graphics in tagged Figure with alt."},
    "8.2.5.27": {"kind": "table", "hint": "Add Scope/Headers via \\tagpdfsetup{table/header-rows={1}} and verify \\multicolumn spans."},
    "8.2.5.28": {"kind": "formula", "hint": "Verify MathML Associated File / MathML-SE output under LuaLaTeX."},
    "8.4.5.7":  {"kind": "document", "hint": "Use Unicode OpenType fonts via fontspec under LuaLaTeX so every glyph maps cleanly to Unicode."},
    "8.4.5.8":  {"kind": "document", "hint": "Avoid Type 3 bitmap fonts; use scalable OpenType/Type 1 fonts with full ToUnicode maps."},
    "8.9.1":    {"kind": "link", "hint": "Ensure link annotations (\\href, \\ref) are properly nested inside <Link> structure elements via hyperref."},
    "8.9.2":    {"kind": "link", "hint": "Provide descriptive link contents or /Contents alt text on link annotations."},
    "8.11":     {"kind": "document", "hint": "Ensure XMP metadata stream declares PDF/UA-2 identification via \\DocumentMetadata{pdfstandard=ua-2}."},
}


def _norm_text(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _emit_post(
    diags: list[dict[str, Any]],
    project: Project,
    config: LtxuaConfig | None,
    rule_id: str,
    file: str,
    line: int,
    col: int,
    message: str,
    confidence: str,
    custom_hint: str | None = None,
) -> None:
    meta = RULE_CATALOG.get(rule_id)
    if not meta:
        return
    doc = project.docs_by_file.get(file)
    pragmas = doc.pragmas if doc else None
    if is_suppressed(rule_id, line or 1, pragmas, config):
        return
    diags.append(
        {
            "rule_id": rule_id,
            "family": meta["family"],
            "severity": effective_severity(rule_id, meta["severity"], config),
            "file": file or project.root,
            "line": line or 1,
            "col": col or 1,
            "message": message,
            "reference": meta["reference"],
            "hint": custom_hint or meta["hint"],
            "confidence": confidence or "approximate",
            "source": "post",
        }
    )


def build_source_index(project: Project) -> dict[str, Any]:
    idx: dict[str, Any] = {
        "root": project.root,
        "docmeta": None,
        "title": None,
        "figures": [],
        "tables": [],
        "headings": [],
        "formulas": [],
        "links": [],
    }

    captions_by_file: dict[str, list[dict[str, Any]]] = {}
    for cmd in project.commands:
        if cmd.name == "DocumentMetadata" and idx["docmeta"] is None:
            idx["docmeta"] = {"file": cmd.file, "line": cmd.line, "col": cmd.col}
        elif cmd.name in ("title", "hypersetup") and idx["title"] is None:
            idx["title"] = {"file": cmd.file, "line": cmd.line, "col": cmd.col}
        elif cmd.name in ("caption", "captionof"):
            cap_text = (cmd.args[1] if cmd.name == "captionof" and len(cmd.args) >= 2 else (cmd.args[0] if cmd.args else "")).strip()
            captions_by_file.setdefault(cmd.file, []).append({"line": cmd.line, "col": cmd.col, "text": cap_text})
        elif cmd.name == "href":
            idx["links"].append(
                {"file": cmd.file, "line": cmd.line, "col": cmd.col, "text": (cmd.args[1] if len(cmd.args) >= 2 else "").strip()}
            )
        elif cmd.name in ("part", "part*", "chapter", "chapter*", "section", "section*", "subsection", "subsection*", "subsubsection", "subsubsection*"):
            idx["headings"].append(
                {
                    "file": cmd.file,
                    "line": cmd.line,
                    "col": cmd.col,
                    "cmd": cmd.name,
                    "text": (cmd.args[0] if cmd.args else "").strip(),
                }
            )

    def find_caption_in_span(file: str, start_line: int, end_line: int) -> str:
        for c in captions_by_file.get(file, []):
            if start_line <= c["line"] <= end_line:
                return c["text"]
        return ""

    figure_envs = [e for e in project.environments if e.name in ("figure", "figure*")]
    table_envs = [e for e in project.environments if e.name in ("table", "table*")]

    for env in project.environments:
        if env.name in ("equation", "equation*", "align", "align*", "gather", "gather*"):
            idx["formulas"].append({"file": env.file, "line": env.line, "col": env.col})

    for cmd in project.commands:
        if cmd.name == "includegraphics":
            cap = ""
            for fenv in figure_envs:
                if fenv.file == cmd.file and fenv.line <= cmd.line <= fenv.end_line:
                    cap = find_caption_in_span(fenv.file, fenv.line, fenv.end_line)
                    break
            idx["figures"].append({"file": cmd.file, "line": cmd.line, "col": cmd.col, "caption": cap})

    for env in project.environments:
        if env.name in ("tikzpicture", "pgfpicture", "circuitikz"):
            cap = ""
            for fenv in figure_envs:
                if fenv.file == env.file and fenv.line <= env.line <= fenv.end_line:
                    cap = find_caption_in_span(fenv.file, fenv.line, fenv.end_line)
                    break
            idx["figures"].append({"file": env.file, "line": env.line, "col": env.col, "caption": cap})
        elif env.name in ("tabular", "tabular*", "tabularx", "longtable"):
            cap = ""
            for tenv in table_envs:
                if tenv.file == env.file and tenv.line <= env.line <= tenv.end_line:
                    cap = find_caption_in_span(tenv.file, tenv.line, tenv.end_line)
                    break
            if not cap and env.name == "longtable":
                cap = find_caption_in_span(env.file, env.line, env.end_line)
            idx["tables"].append({"file": env.file, "line": env.line, "col": env.col, "caption": cap})

    for dm in project.dollar_display_math:
        idx["formulas"].append({"file": dm["file"], "line": dm["line"], "col": dm["col"]})

    return idx


def _correlate_item(
    items: list[dict[str, Any]],
    text_hint: str,
    seq_index_1based: int | None,
    root_file: str,
) -> tuple[str, int, int, str]:
    hint_norm = _norm_text(text_hint)
    if hint_norm:
        for item in items:
            cand = _norm_text(item.get("caption") or item.get("text") or "")
            if cand and (cand == hint_norm or hint_norm in cand or cand in hint_norm):
                return item["file"], item["line"], item["col"], "exact"

    if seq_index_1based is not None and 1 <= seq_index_1based <= len(items):
        item = items[seq_index_1based - 1]
        return item["file"], item["line"], item["col"], "approximate"

    return root_file, 1, 1, "approximate"


def audit_log(log_path: str, project: Project, config: LtxuaConfig | None, diags: list[dict[str, Any]]) -> str | None:
    try:
        with open(log_path, "r", encoding="utf-8", errors="replace") as fh:
            lines = [ln.rstrip("\r\n") for ln in fh]
    except OSError as exc:
        return f"Cannot read .log file: {exc}"

    file_stack = [project.root]

    def resolve_stack_file(raw_f: str) -> str:
        clean = raw_f.replace("\\", "/")
        if clean.startswith("./"):
            clean = clean[2:]
        for pf in project.files:
            if pf == clean or pf.endswith(clean):
                return pf
        return clean

    for i, line in enumerate(lines):
        for m in re.finditer(r"\((\.?/[^()\s]+\.tex)", line):
            file_stack.append(resolve_stack_file(m.group(1)))
        if re.match(r"^\s*\)", line) and len(file_stack) > 1:
            file_stack.pop()

        cur_file = file_stack[-1] if file_stack else project.root
        next_line = lines[i + 1] if i + 1 < len(lines) else ""
        m_ln = (
            re.search(r"on input line (\d+)", line)
            or re.search(r"on input line (\d+)", next_line)
            or re.match(r"^l\.(\d+)", line)
        )
        line_num = int(m_ln.group(1)) if m_ln else None
        conf = "exact" if line_num is not None else "approximate"

        if (
            "Package tagpdf Error:" in line
            or re.search(r"tagpdf Warning:.*(?:not closed|already open|socket)", line)
            or "structure stack not empty" in line
            or re.search(r"pdfmanagement Warning:.*conflict", line)
            or re.search(r"LaTeX socket.*conflict", line)
        ):
            _emit_post(
                diags, project, config, "UA-POST-001", cur_file, line_num or 1, 1,
                f"Log diagnostic: {line.strip()}", conf,
            )
        elif (
            "luamml Warning:" in line
            or "Missing character:" in line
            or "ToUnicode" in line
            or "ActualText" in line
            or "cannot map glyph" in line
        ):
            _emit_post(
                diags, project, config, "UA-POST-002", cur_file, line_num or 1, 1,
                f"Log Unicode/math diagnostic: {line.strip()}", conf,
            )

    return None


def _elem_text(elem: ET.Element) -> str:
    return re.sub(r"\s+", " ", "".join(elem.itertext())).strip()


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _find_caption_hint(elem: ET.Element, parent: ET.Element | None) -> str:
    for ch in elem:
        if _local_tag(ch.tag) == "Caption":
            return _elem_text(ch)
    if parent is not None:
        for sib in parent:
            if _local_tag(sib.tag) == "Caption":
                return _elem_text(sib)
    return ""


def audit_tags_xml(
    xml_path: str,
    project: Project,
    source_index: dict[str, Any],
    config: LtxuaConfig | None,
    diags: list[dict[str, Any]],
) -> str | None:
    try:
        tree = ET.parse(xml_path)
    except (OSError, ET.ParseError) as exc:
        return f"Cannot parse tags XML file: {exc}"

    root = tree.getroot()
    fig_seq = 0
    tab_seq = 0
    form_seq = 0
    head_seq = 0
    prev_hlevel: int | None = None

    def walk(node: ET.Element, parent: ET.Element | None) -> None:
        nonlocal fig_seq, tab_seq, form_seq, head_seq, prev_hlevel
        tag = _local_tag(node.tag)
        attrs = node.attrib

        if tag == "Document":
            lang = (attrs.get("Lang") or attrs.get("{http://www.w3.org/XML/1998/namespace}lang") or attrs.get("lang") or "").strip()
            title = (attrs.get("Title") or attrs.get("title") or "").strip()
            dloc = source_index["docmeta"] or {"file": project.root, "line": 1, "col": 1}
            if not lang:
                _emit_post(
                    diags, project, config, "UA-POST-004", dloc["file"], dloc["line"], dloc["col"],
                    "Compiled PDF root <Document> is missing Lang attribute.", "exact",
                    "Set lang=en-US (or appropriate BCP-47 tag) in \\DocumentMetadata{...}.",
                )
            if not title:
                tloc = source_index["title"] or dloc
                _emit_post(
                    diags, project, config, "UA-POST-004", tloc["file"], tloc["line"], tloc["col"],
                    "Compiled PDF root <Document> is missing Title attribute.", "exact",
                    "Define \\title{...} or \\hypersetup{pdftitle={...}}.",
                )
        elif tag == "Figure":
            fig_seq += 1
            alt = (attrs.get("Alt") or attrs.get("alt") or "").strip()
            actual = (attrs.get("ActualText") or attrs.get("actualtext") or "").strip()
            role = (attrs.get("role") or "").lower()
            if role != "artifact" and not alt and not actual:
                cap_hint = _find_caption_hint(node, parent)
                f, l, c, conf = _correlate_item(source_index["figures"], cap_hint, fig_seq, project.root)
                _emit_post(
                    diags, project, config, "UA-POST-003", f, l, c,
                    f"Compiled PDF <Figure> (#{fig_seq}) lacks Alt and ActualText attributes.", conf,
                    "Add alt={concise description} or artifact to the corresponding \\includegraphics or drawing.",
                )
        elif tag == "Table":
            tab_seq += 1
            has_th = any(_local_tag(desc.tag) == "TH" for desc in node.iter())
            if not has_th:
                cap_hint = _find_caption_hint(node, parent)
                f, l, c, conf = _correlate_item(source_index["tables"], cap_hint, tab_seq, project.root)
                _emit_post(
                    diags, project, config, "UA-POST-003", f, l, c,
                    f"Compiled PDF <Table> (#{tab_seq}) contains no <TH> header cells.", conf,
                    "Declare header rows via \\tagpdfsetup{table/header-rows={1}} (or table/tagging=presentation for layout grids).",
                )
        elif tag == "Formula":
            form_seq += 1
            alt = (attrs.get("Alt") or attrs.get("ActualText") or "").strip()
            af = (attrs.get("AF") or "").strip()
            has_mml = bool(af) or any(_local_tag(desc.tag) in ("math", "MathML") for desc in node.iter())
            if not has_mml and not alt:
                f, l, c, conf = _correlate_item(source_index["formulas"], "", form_seq, project.root)
                _emit_post(
                    diags, project, config, "UA-POST-003", f, l, c,
                    f"Compiled PDF <Formula> (#{form_seq}) lacks MathML Associated File and ActualText/Alt.", conf,
                    "Enable tagging-setup={math/setup=mathml-SE} under LuaLaTeX or supply ActualText.",
                )
        else:
            m_h = re.match(r"^H([1-6])$", tag)
            if m_h:
                lvl = int(m_h.group(1))
                head_seq += 1
                if prev_hlevel is not None and lvl > prev_hlevel + 1:
                    htext = _elem_text(node)
                    f, l, c, conf = _correlate_item(source_index["headings"], htext, head_seq, project.root)
                    _emit_post(
                        diags, project, config, "UA-POST-004", f, l, c,
                        f"Compiled PDF heading skip: <H{prev_hlevel}> followed by <H{lvl}> ('{htext}').",
                        conf,
                        "Fix skipped sectioning hierarchy so headings increase by at most one level at a time.",
                    )
                prev_hlevel = lvl

        for ch in node:
            walk(ch, node)

    walk(root, None)
    return None


def _lookup_clause_mapping(clause: str) -> dict[str, str]:
    if clause in VERAPDF_CLAUSE_MAP:
        return VERAPDF_CLAUSE_MAP[clause]
    for prefix, info in VERAPDF_CLAUSE_MAP.items():
        if clause.startswith(prefix):
            return info
    return {"kind": "document", "hint": RULE_CATALOG["UA-POST-005"]["hint"]}


def audit_verapdf_json(
    json_path: str,
    project: Project,
    source_index: dict[str, Any],
    config: LtxuaConfig | None,
    diags: list[dict[str, Any]],
) -> str | None:
    try:
        with open(json_path, "r", encoding="utf-8") as fh:
            parsed = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        return f"Cannot read/parse veraPDF JSON file: {exc}"

    if not isinstance(parsed, dict):
        return "Invalid veraPDF JSON root object"

    failed_rules: list[dict[str, Any]] = []
    if isinstance(parsed.get("report"), dict) and isinstance(parsed["report"].get("jobs"), list):
        for job in parsed["report"]["jobs"]:
            vr = job.get("validationResult") if isinstance(job, dict) else None
            details = vr.get("details") if isinstance(vr, dict) else None
            summaries = details.get("ruleSummaries") if isinstance(details, dict) else None
            if isinstance(summaries, list):
                for rs in summaries:
                    if isinstance(rs, dict) and rs.get("ruleStatus") == "FAILED":
                        failed_rules.append(rs)
    elif isinstance(parsed.get("failedRules"), list):
        for rs in parsed["failedRules"]:
            if isinstance(rs, dict):
                failed_rules.append(rs)

    for rule in failed_rules:
        clause = str(rule.get("clause") or "unknown")
        desc = str(rule.get("description") or "ISO 14289-2 validation failure")
        mapped = _lookup_clause_mapping(clause)
        checks = rule.get("checks")
        if not isinstance(checks, list) or not checks:
            checks = [{}]

        for chk in checks:
            ctx = str(chk.get("context") or "") if isinstance(chk, dict) else ""
            cap_hint = str(chk.get("captionHint") or "") if isinstance(chk, dict) else ""
            f, l, c, conf = project.root, 1, 1, "approximate"

            m_fig = re.search(r"SEFigure\[(\d+)\]", ctx)
            m_tab = re.search(r"SETable\[(\d+)\]", ctx)
            m_h = re.search(r"SEH[1-6]\[(\d+)\]", ctx)

            if m_fig:
                f, l, c, conf = _correlate_item(source_index["figures"], cap_hint, int(m_fig.group(1)) + 1, project.root)
            elif m_tab:
                f, l, c, conf = _correlate_item(source_index["tables"], cap_hint, int(m_tab.group(1)) + 1, project.root)
            elif m_h:
                f, l, c, conf = _correlate_item(source_index["headings"], cap_hint, int(m_h.group(1)) + 1, project.root)
            elif mapped["kind"] == "document":
                dloc = source_index["docmeta"] or {"file": project.root, "line": 1, "col": 1}
                f, l, c, conf = dloc["file"], dloc["line"], dloc["col"], "exact"
            elif mapped["kind"] in ("figure", "figure_or_table"):
                f, l, c, conf = _correlate_item(source_index["figures"], cap_hint, 1, project.root)
            elif mapped["kind"] == "table":
                f, l, c, conf = _correlate_item(source_index["tables"], cap_hint, 1, project.root)
            elif mapped["kind"] == "heading":
                f, l, c, conf = _correlate_item(source_index["headings"], cap_hint, 1, project.root)
            elif mapped["kind"] == "formula":
                f, l, c, conf = _correlate_item(source_index["formulas"], cap_hint, 1, project.root)

            _emit_post(
                diags, project, config, "UA-POST-005", f, l, c,
                f"veraPDF ISO 14289-2 clause {clause}: {desc}", conf, mapped["hint"],
            )

    return None


def run(project: Project, opts: CliOptions, config: LtxuaConfig | None) -> tuple[list[dict[str, Any]] | None, str | None]:
    diags: list[dict[str, Any]] = []
    source_index = build_source_index(project)

    if opts.log:
        err = audit_log(opts.log, project, config, diags)
        if err:
            return None, err

    if opts.tags:
        err = audit_tags_xml(opts.tags, project, source_index, config, diags)
        if err:
            return None, err

    if opts.verapdf:
        err = audit_verapdf_json(opts.verapdf, project, source_index, config, diags)
        if err:
            return None, err

    return diags, None
