"""rules_static.py — 31 static preflight rules (META, PKG, FIG, TAB, STR, TAG)."""

from __future__ import annotations

import os
import re
from typing import Any

from . import statusdb as statusdb_mod
from .config import LtxuaConfig, effective_severity, is_suppressed
from .lexer import parse_keyval
from .project import Project

RULE_CATALOG: dict[str, dict[str, str]] = {
    "UA-META-001": {
        "id": "UA-META-001", "family": "META", "severity": "error",
        "title": "Missing \\DocumentMetadata",
        "reference": "ISO 14289-2 §8.2 / LaTeX Tagging Project",
        "hint": "Add \\DocumentMetadata{lang=en, pdfversion=2.0, pdfstandard=ua-2, tagging=on} before \\documentclass.",
    },
    "UA-META-002": {
        "id": "UA-META-002", "family": "META", "severity": "error",
        "title": "\\DocumentMetadata placed after \\documentclass",
        "reference": "LaTeX PDF Management / pdfmanagement",
        "hint": "Move \\DocumentMetadata{...} so that it appears strictly before \\documentclass.",
    },
    "UA-META-003": {
        "id": "UA-META-003", "family": "META", "severity": "error",
        "title": "Tagging not enabled in \\DocumentMetadata",
        "reference": "ISO 14289-2 §8.2",
        "hint": "Add tagging=on inside \\DocumentMetadata{...}.",
    },
    "UA-META-004": {
        "id": "UA-META-004", "family": "META", "severity": "error",
        "title": "Missing or invalid BCP-47 language tag",
        "reference": "ISO 14289-2 §8.2.5.14 / BCP-47",
        "hint": "Specify a valid BCP-47 language tag in \\DocumentMetadata{...}, e.g., lang=en or lang=en-US.",
    },
    "UA-META-005": {
        "id": "UA-META-005", "family": "META", "severity": "warning",
        "title": "Incomplete PDF/UA-2 standard, version, or title metadata",
        "reference": "ISO 14289-2 §8.2.1 / §8.8",
        "hint": "Set pdfstandard=ua-2, pdfversion=2.0 in \\DocumentMetadata and define \\title{...} or \\hypersetup{pdftitle={...}}.",
    },
    "UA-META-006": {
        "id": "UA-META-006", "family": "META", "severity": "warning",
        "title": "Math content present without MathML-SE or explicit math tagging setup",
        "reference": "ISO 14289-2 §8.2.5.20 / LaTeX luamml",
        "hint": "Add tagging-setup={math/setup=mathml-SE} inside \\DocumentMetadata{...} (requires LuaLaTeX).",
    },
    "UA-PKG-001": {
        "id": "UA-PKG-001", "family": "PKG", "severity": "error",
        "title": "Class or package is incompatible with LaTeX tagging",
        "reference": "LaTeX Tagging Project latex-tagging-status",
        "hint": "Replace or remove the incompatible package/class with a tagging-compatible alternative.",
    },
    "UA-PKG-002": {
        "id": "UA-PKG-002", "family": "PKG", "severity": "warning",
        "title": "Class or package is only partially compatible with tagging",
        "reference": "LaTeX Tagging Project latex-tagging-status",
        "hint": "Review the latex-tagging-status note and verify the compiled PDF structure tree with 'ltxua audit --tags'.",
    },
    "UA-PKG-003": {
        "id": "UA-PKG-003", "family": "PKG", "severity": "info",
        "title": "Class or package has unknown tagging compatibility",
        "reference": "LaTeX Tagging Project latex-tagging-status",
        "hint": "Test the compiled PDF with 'ltxua audit --tags' and check upstream latex-tagging-status.",
    },
    "UA-PKG-004": {
        "id": "UA-PKG-004", "family": "PKG", "severity": "error",
        "title": "Deprecated or legacy accessibility package loaded",
        "reference": "LaTeX Tagging Project / tagpdf migration",
        "hint": "Remove legacy accessibility packages and use native \\DocumentMetadata{tagging=on, pdfstandard=ua-2}.",
    },
    "UA-PKG-005": {
        "id": "UA-PKG-005", "family": "PKG", "severity": "warning",
        "title": "Non-LuaLaTeX engine or pdfTeX-only package used with MathML-SE / PDF/UA-2",
        "reference": "LaTeX luamml / LuaLaTeX requirement",
        "hint": "Compile with lualatex and remove pdfTeX/XeTeX-only encoding packages (e.g., inputenc, cmap).",
    },
    "UA-FIG-001": {
        "id": "UA-FIG-001", "family": "FIG", "severity": "error",
        "title": "Graphic missing alt text or artifact declaration",
        "reference": "ISO 14289-2 §8.2.5.26",
        "hint": "Add alt={concise description} or artifact to \\includegraphics[...]{...}.",
    },
    "UA-FIG-002": {
        "id": "UA-FIG-002", "family": "FIG", "severity": "error",
        "title": "Graphic has empty or whitespace-only alt text",
        "reference": "ISO 14289-2 §8.2.5.26",
        "hint": "Provide meaningful alternative text inside alt={...}, or mark decorative graphics with artifact.",
    },
    "UA-FIG-003": {
        "id": "UA-FIG-003", "family": "FIG", "severity": "warning",
        "title": "Graphic uses placeholder or filename-like alt text",
        "reference": "ISO 14289-2 §8.2.5.26 / WCAG 1.1.1",
        "hint": "Replace placeholder alt text with a concise description of the information conveyed by the graphic.",
    },
    "UA-FIG-004": {
        "id": "UA-FIG-004", "family": "FIG", "severity": "warning",
        "title": "Vector drawing environment lacks alt text or artifact tagging wrapper",
        "reference": "ISO 14289-2 §8.2.5.26",
        "hint": "Wrap tikzpicture/pgfpicture/circuitikz with \\tagstructbegin{tag=Figure, alt={...}} ... \\tagstructend or mark as artifact.",
    },
    "UA-FIG-005": {
        "id": "UA-FIG-005", "family": "FIG", "severity": "info",
        "title": "Non-artifact figure environment lacks \\caption",
        "reference": "ISO 14289-2 §8.2.5.26 / Document Usability",
        "hint": "Add a descriptive \\caption{...} inside the figure environment (or mark decorative images as artifact).",
    },
    "UA-TAB-001": {
        "id": "UA-TAB-001", "family": "TAB", "severity": "warning",
        "title": "Table environment lacks table header or presentation tagging declaration",
        "reference": "ISO 14289-2 §8.2.5.26 / LaTeX table socket",
        "hint": "Add \\tagpdfsetup{table/header-rows={1}} (or table/tagging=presentation for layout tables).",
    },
    "UA-TAB-002": {
        "id": "UA-TAB-002", "family": "TAB", "severity": "warning",
        "title": "Captioned data table sets table/header-rows=0 without header columns",
        "reference": "ISO 14289-2 §8.2.5.26",
        "hint": "Set table/header-rows={1} or table/header-columns={1} for captioned data tables.",
    },
    "UA-TAB-003": {
        "id": "UA-TAB-003", "family": "TAB", "severity": "info",
        "title": "Table uses \\multicolumn or \\multirow requiring header-scope audit",
        "reference": "ISO 14289-2 §8.2.5.26",
        "hint": "Inspect compiled table cell headers and scopes using 'ltxua audit --tags'.",
    },
    "UA-TAB-004": {
        "id": "UA-TAB-004", "family": "TAB", "severity": "warning",
        "title": "Nested tabular environment breaks simple table tagging",
        "reference": "ISO 14289-2 §8.2.5.26",
        "hint": "Flatten nested tabular structures or mark outer layout grids with table/tagging=presentation.",
    },
    "UA-TAB-005": {
        "id": "UA-TAB-005", "family": "TAB", "severity": "info",
        "title": "Layout tabular inside \\author, \\title, or titlepage lacks presentation tagging",
        "reference": "ISO 14289-2 §8.2.5.26",
        "hint": "Add \\tagpdfsetup{table/tagging=presentation} before layout-only tabular grids.",
    },
    "UA-STR-001": {
        "id": "UA-STR-001", "family": "STR", "severity": "error",
        "title": "Skipped section heading hierarchy level",
        "reference": "ISO 14289-2 §8.2.5.12",
        "hint": "Avoid skipping heading levels; insert intermediate sectioning commands.",
    },
    "UA-STR-002": {
        "id": "UA-STR-002", "family": "STR", "severity": "error",
        "title": "Empty section heading",
        "reference": "ISO 14289-2 §8.2.5.12",
        "hint": "Provide a descriptive non-empty title inside the sectioning command.",
    },
    "UA-STR-003": {
        "id": "UA-STR-003", "family": "STR", "severity": "error",
        "title": "Plain-TeX $$...$$ display math bypasses LaTeX math tagging",
        "reference": "ISO 14289-2 §8.2.5.20 / LaTeX luamml",
        "hint": "Replace $$...$$ with \\[...\\] or an equation/align environment.",
    },
    "UA-STR-004": {
        "id": "UA-STR-004", "family": "STR", "severity": "warning",
        "title": "Non-descriptive or bare-URL \\href link text",
        "reference": "ISO 14289-2 §8.2.5.26 / WCAG 2.4.4",
        "hint": "Use descriptive link text in \\href{url}{text} that explains the link destination.",
    },
    "UA-STR-005": {
        "id": "UA-STR-005", "family": "STR", "severity": "info",
        "title": "Standalone visual pseudo-heading without sectioning command",
        "reference": "ISO 14289-2 §8.2.5.12",
        "hint": "Replace manual bold/size pseudo-headings with semantic \\section or \\subsection commands.",
    },
    "UA-STR-006": {
        "id": "UA-STR-006", "family": "STR", "severity": "info",
        "title": "Color-only emphasis (\\textcolor) without semantic wrapper",
        "reference": "WCAG 1.4.1 (Use of Color)",
        "hint": "Pair \\textcolor with semantic emphasis (\\emph, \\textbf) or textual structure.",
    },
    "UA-TAG-001": {
        "id": "UA-TAG-001", "family": "TAG", "severity": "error",
        "title": "Unbalanced \\tagstructbegin / \\tagstructend",
        "reference": "LaTeX tagpdf",
        "hint": "Match every \\tagstructbegin{...} with a corresponding \\tagstructend in the same scope.",
    },
    "UA-TAG-002": {
        "id": "UA-TAG-002", "family": "TAG", "severity": "error",
        "title": "Unbalanced \\tagmcbegin / \\tagmcend",
        "reference": "LaTeX tagpdf",
        "hint": "Match every \\tagmcbegin{...} with a corresponding \\tagmcend.",
    },
    "UA-TAG-003": {
        "id": "UA-TAG-003", "family": "TAG", "severity": "warning",
        "title": "Deprecated pre-v1.0 tagpdf key or command",
        "reference": "LaTeX tagpdf v1.0+ migration",
        "hint": "Replace deprecated pre-v1.0 tagpdf keys/commands with modern \\DocumentMetadata / tagpdf v1.0+ interfaces.",
    },
    "UA-TAG-004": {
        "id": "UA-TAG-004", "family": "TAG", "severity": "warning",
        "title": "Raw low-level PDF injection command may emit untagged content",
        "reference": "ISO 14289-2 §8.2 / PDF Content Streams",
        "hint": "Replace \\pdfcatalog, \\special, or \\pdfliteral with LaTeX pdfmanagement / tagpdf interfaces.",
    },
}

LEGACY_ACCESSIBILITY_PKGS = {"accessibility", "accsupp", "axessibility"}
PDFTEX_ONLY_PKGS = {"inputenc", "cmap", "xeCJK"}

PLACEHOLDER_ALTS = {
    "image", "figure", "fig", "picture", "photo", "graphic", "diagram",
    "plot", "chart", "todo", "tbd", "placeholder", "alt text",
    "insert alt", "insert alt text", "xxx", "n/a",
}

DRAWING_ENVS = {"tikzpicture", "pgfpicture", "circuitikz"}
BASE_TABLE_ENVS = {"tabular", "tabular*", "tabularx", "longtable", "tabulary"}

HEADING_LEVELS = {
    "part": 0, "part*": 0,
    "chapter": 1, "chapter*": 1,
    "section": 2, "section*": 2,
    "subsection": 3, "subsection*": 3,
    "subsubsection": 4, "subsubsection*": 4,
    "paragraph": 5, "paragraph*": 5,
    "subparagraph": 6, "subparagraph*": 6,
}

GENERIC_LINK_TEXT = {
    "click here", "here", "link", "this link", "more",
    "read more", "website", "url", "page", "details",
}

DEPRECATED_TAGPDF_KEYS = {
    "uncompress", "activate-all", "interwordspace", "newattribute",
    "paratagging", "add-new-tag", "tabsorder",
}

DEPRECATED_TAGPDF_CMDS = {"tagpdfparaOn", "tagpdfparaOff"}
RAW_PDF_CMDS = {"pdfcatalog", "special", "pdfliteral"}


def _is_valid_bcp47(lang: Any) -> bool:
    if not isinstance(lang, str):
        return False
    t = lang.strip()
    if not t:
        return False
    parts = t.split("-")
    primary = parts[0]
    if not primary.isalpha() or not (2 <= len(primary) <= 3):
        return False
    for sub in parts[1:]:
        if not sub.isalnum() or not (1 <= len(sub) <= 8):
            return False
    return True


def _is_placeholder_alt(alt: str, img_path: str) -> bool:
    norm = re.sub(r"[\s_-]+", " ", alt.strip().lower())
    if norm in PLACEHOLDER_ALTS:
        return True
    if re.match(r"^(?:todo|tbd)[:\s-]", norm):
        return True
    if re.match(r"^(?:fig|figure|image|img)[\s_-]?\d+$", norm):
        return True
    if re.search(r"\.(?:png|jpe?g|pdf|eps|svg|gif|tiff?)$", norm):
        return True
    if img_path:
        base = os.path.basename(img_path.replace("\\", "/")).lower()
        stem = os.path.splitext(base)[0]
        if norm == base or (stem and norm == stem):
            return True
    return False


def _is_table_env(name: str, config: LtxuaConfig | None) -> bool:
    if name in BASE_TABLE_ENVS:
        return True
    if config and name in config.custom_tables:
        return True
    return False


def _emit(
    diags: list[dict[str, Any]],
    project: Project,
    config: LtxuaConfig | None,
    rule_id: str,
    file: str,
    line: int,
    col: int,
    message: str,
    custom_hint: str | None = None,
) -> None:
    meta = RULE_CATALOG.get(rule_id)
    if not meta:
        return
    doc = project.docs_by_file.get(file)
    pragmas = doc.pragmas if doc else None
    if is_suppressed(rule_id, line, pragmas, config):
        return
    diags.append(
        {
            "rule_id": rule_id,
            "family": meta["family"],
            "severity": effective_severity(rule_id, meta["severity"], config),
            "file": file,
            "line": line or 1,
            "col": col or 1,
            "message": message,
            "reference": meta["reference"],
            "hint": custom_hint or meta["hint"],
            "confidence": "exact",
            "source": "static",
        }
    )


def run(project: Project, statusdb: statusdb_mod.StatusDB | None, config: LtxuaConfig | None) -> list[dict[str, Any]]:
    diags: list[dict[str, Any]] = []

    # 1. META family (UA-META-001 .. UA-META-006)
    dm_cmd = None
    dm_idx = None
    dc_cmd = None
    dc_idx = None
    has_title = False
    math_setup_configured = False
    mathml_requested = False
    dm_kv: dict[str, Any] = {}

    for idx, cmd in enumerate(project.commands):
        if cmd.name == "DocumentMetadata" and dm_cmd is None:
            dm_cmd = cmd
            dm_idx = idx
            dm_kv = parse_keyval(cmd.args[0] if cmd.args else "")
            ts = dm_kv.get("tagging-setup")
            if isinstance(ts, str):
                tskv = parse_keyval(ts)
                if "math/setup" in tskv:
                    math_setup_configured = True
                    if "mathml" in str(tskv["math/setup"]).lower():
                        mathml_requested = True
            if isinstance(dm_kv.get("testphase"), str) and "math" in dm_kv["testphase"].lower():
                math_setup_configured = True
            if isinstance(dm_kv.get("pdfstandard"), str) and "ua-2" in dm_kv["pdfstandard"].lower():
                mathml_requested = True
        elif cmd.name == "documentclass" and dc_cmd is None:
            dc_cmd = cmd
            dc_idx = idx
        elif cmd.name == "title":
            if (cmd.args[0] if cmd.args else "").strip():
                has_title = True
        elif cmd.name == "hypersetup":
            hkv = parse_keyval(cmd.args[0] if cmd.args else "")
            if isinstance(hkv.get("pdftitle"), str) and hkv["pdftitle"].strip():
                has_title = True
        elif cmd.name == "tagpdfsetup":
            tkv = parse_keyval(cmd.args[0] if cmd.args else "")
            if "math/setup" in tkv:
                math_setup_configured = True
                if "mathml" in str(tkv["math/setup"]).lower():
                    mathml_requested = True

    if dm_cmd is None:
        tf = dc_cmd.file if dc_cmd else project.root
        tl = dc_cmd.line if dc_cmd else 1
        tc = dc_cmd.col if dc_cmd else 1
        _emit(
            diags, project, config, "UA-META-001", tf, tl, tc,
            "Document is missing \\DocumentMetadata{...} before \\documentclass.",
        )
    else:
        if dc_idx is not None and dm_idx is not None and dm_idx > dc_idx:
            _emit(
                diags, project, config, "UA-META-002", dm_cmd.file, dm_cmd.line, dm_cmd.col,
                "\\DocumentMetadata appears after \\documentclass (must precede \\documentclass).",
            )

        tagging_val = dm_kv.get("tagging")
        if tagging_val not in ("on", "true", True):
            _emit(
                diags, project, config, "UA-META-003", dm_cmd.file, dm_cmd.line, dm_cmd.col,
                "\\DocumentMetadata does not enable tagging (expected tagging=on).",
            )

        lang_val = dm_kv.get("lang")
        if not _is_valid_bcp47(lang_val):
            _emit(
                diags, project, config, "UA-META-004", dm_cmd.file, dm_cmd.line, dm_cmd.col,
                f"\\DocumentMetadata is missing a valid BCP-47 lang=... attribute (got: {lang_val or 'none'}).",
            )

        missing_meta: list[str] = []
        std_val = dm_kv.get("pdfstandard", "")
        if not (isinstance(std_val, str) and "ua-2" in std_val.lower()):
            missing_meta.append("pdfstandard=ua-2")
        ver_val = dm_kv.get("pdfversion", "")
        if not (isinstance(ver_val, str) and ver_val.strip() == "2.0"):
            missing_meta.append("pdfversion=2.0")
        if not has_title:
            missing_meta.append("document title (\\title or \\hypersetup{pdftitle=...})")
        if missing_meta:
            _emit(
                diags, project, config, "UA-META-005", dm_cmd.file, dm_cmd.line, dm_cmd.col,
                f"Missing PDF/UA-2 metadata: {', '.join(missing_meta)}.",
            )

    if project.has_math and not math_setup_configured:
        mf = dm_cmd.file if dm_cmd else (dc_cmd.file if dc_cmd else project.root)
        ml = dm_cmd.line if dm_cmd else (dc_cmd.line if dc_cmd else 1)
        mc = dm_cmd.col if dm_cmd else (dc_cmd.col if dc_cmd else 1)
        _emit(
            diags, project, config, "UA-META-006", mf, ml, mc,
            "Math content detected without tagging-setup={math/setup=mathml-SE} (or explicit math/setup).",
        )

    # 2. PKG family (UA-PKG-001 .. UA-PKG-005)
    lualatex_recommended = mathml_requested or (dm_cmd is not None and project.has_math)
    if lualatex_recommended and project.tex_program in ("pdflatex", "xelatex"):
        _emit(
            diags, project, config, "UA-PKG-005", project.root, 1, 1,
            f"Magic comment selects '{project.tex_program}', but MathML-SE / PDF/UA-2 tagging requires LuaLaTeX.",
        )

    for cmd in project.commands:
        if cmd.name in ("documentclass", "usepackage", "RequirePackage"):
            raw_list = cmd.args[0] if cmd.args else ""
            opt_raw = cmd.opt_args[0] if cmd.opt_args else ""
            for item in raw_list.split(","):
                pkg = item.strip()
                if not pkg:
                    continue
                if pkg in LEGACY_ACCESSIBILITY_PKGS:
                    _emit(
                        diags, project, config, "UA-PKG-004", cmd.file, cmd.line, cmd.col,
                        f"Deprecated accessibility package '{pkg}' conflicts with native LaTeX tagging.",
                        f"Remove \\usepackage{{{pkg}}} and use \\DocumentMetadata{{tagging=on, pdfstandard=ua-2}}.",
                    )
                elif pkg == "tagpdf" and dm_cmd is None:
                    _emit(
                        diags, project, config, "UA-PKG-004", cmd.file, cmd.line, cmd.col,
                        "Direct \\usepackage{tagpdf} loaded without \\DocumentMetadata.",
                        "Use \\DocumentMetadata{tagging=on, pdfstandard=ua-2} instead of loading tagpdf directly.",
                    )
                else:
                    if lualatex_recommended or dm_cmd is not None:
                        if pkg in PDFTEX_ONLY_PKGS:
                            _emit(
                                diags, project, config, "UA-PKG-005", cmd.file, cmd.line, cmd.col,
                                f"Package '{pkg}' indicates pdfTeX/XeTeX workflow incompatible with LuaLaTeX MathML-SE.",
                            )
                        elif pkg == "fontenc" and ("T1" in opt_raw or "OT1" in opt_raw):
                            _emit(
                                diags, project, config, "UA-PKG-005", cmd.file, cmd.line, cmd.col,
                                f"Legacy fontenc [{opt_raw}] is unnecessary under LuaLaTeX; prefer fontspec/Unicode fonts.",
                            )

                    if pkg != "tagpdf":
                        entry = statusdb_mod.lookup(statusdb, pkg)
                        if entry is None or entry.status == "unknown":
                            _emit(
                                diags, project, config, "UA-PKG-003", cmd.file, cmd.line, cmd.col,
                                f"Package/class '{pkg}' has unknown tagging compatibility in latex-tagging-status.",
                            )
                        elif entry.status in ("currently-incompatible", "no-support"):
                            hint = f"{entry.note} Replace or remove '{pkg}'." if entry.note else f"Replace or remove '{pkg}'."
                            _emit(
                                diags, project, config, "UA-PKG-001", cmd.file, cmd.line, cmd.col,
                                f"Package/class '{pkg}' is rated '{entry.status}' in latex-tagging-status.",
                                hint,
                            )
                        elif entry.status == "partially-compatible":
                            hint = entry.note or RULE_CATALOG["UA-PKG-002"]["hint"]
                            _emit(
                                diags, project, config, "UA-PKG-002", cmd.file, cmd.line, cmd.col,
                                f"Package/class '{pkg}' is rated 'partially-compatible' in latex-tagging-status.",
                                hint,
                            )

    # Pre-index per-file tagpdf setups, captions, and tag scopes
    preamble_table_setup: dict[str, Any] | None = None
    table_setups_by_file: dict[str, list[dict[str, Any]]] = {}
    captions_by_file: dict[str, list[Any]] = {}
    tag_wraps_by_file: dict[str, list[int]] = {}
    non_artifact_graphics_by_file: dict[str, list[int]] = {}

    for cmd in project.commands:
        in_document = any(e["name"] == "document" for e in cmd.env_stack)
        if cmd.name == "tagpdfsetup":
            tkv = parse_keyval(cmd.args[0] if cmd.args else "")
            tinfo = {
                "line": cmd.line,
                "header_rows": tkv.get("table/header-rows"),
                "header_cols": tkv.get("table/header-columns"),
                "presentation": tkv.get("table/tagging") == "presentation",
                "has_alt": ("alt" in tkv or "artifact" in tkv),
            }
            if tinfo["header_rows"] is not None or tinfo["header_cols"] is not None or tinfo["presentation"]:
                if not in_document:
                    preamble_table_setup = tinfo
                table_setups_by_file.setdefault(cmd.file, []).append(tinfo)
            if tinfo["has_alt"]:
                tag_wraps_by_file.setdefault(cmd.file, []).append(cmd.line)
        elif cmd.name in ("caption", "captionof"):
            captions_by_file.setdefault(cmd.file, []).append(cmd)

    if dm_cmd is not None and isinstance(dm_kv.get("tagging-setup"), str):
        tskv = parse_keyval(dm_kv["tagging-setup"])
        if (
            "table/header-rows" in tskv
            or "table/header-columns" in tskv
            or tskv.get("table/tagging") == "presentation"
        ):
            preamble_table_setup = {
                "line": dm_cmd.line,
                "header_rows": tskv.get("table/header-rows"),
                "header_cols": tskv.get("table/header-columns"),
                "presentation": tskv.get("table/tagging") == "presentation",
            }

    # TAG family (UA-TAG-001 .. UA-TAG-004) + figure alt wrapper spans
    struct_alt_ranges: dict[str, list[tuple[int, int]]] = {}
    for filepath in project.files:
        doc = project.docs_by_file[filepath]
        struct_stack: list[dict[str, Any]] = []
        mc_stack: list[dict[str, Any]] = []
        struct_alt_ranges[filepath] = []

        for cmd in doc.commands:
            if cmd.name == "tagstructbegin":
                kv = parse_keyval(cmd.args[0] if cmd.args else "")
                struct_stack.append(
                    {
                        "line": cmd.line,
                        "col": cmd.col,
                        "has_alt": ("alt" in kv or "artifact" in kv or "actualtext" in kv),
                    }
                )
            elif cmd.name == "tagstructend":
                if not struct_stack:
                    _emit(
                        diags, project, config, "UA-TAG-001", filepath, cmd.line, cmd.col,
                        "Unmatched \\tagstructend without a preceding \\tagstructbegin.",
                    )
                else:
                    top = struct_stack.pop()
                    if top["has_alt"]:
                        struct_alt_ranges[filepath].append((top["line"], cmd.line))
            elif cmd.name == "tagmcbegin":
                kv = parse_keyval(cmd.args[0] if cmd.args else "")
                mc_stack.append(
                    {
                        "line": cmd.line,
                        "col": cmd.col,
                        "has_alt": ("artifact" in kv or "alt" in kv or "actualtext" in kv),
                    }
                )
            elif cmd.name == "tagmcend":
                if not mc_stack:
                    _emit(
                        diags, project, config, "UA-TAG-002", filepath, cmd.line, cmd.col,
                        "Unmatched \\tagmcend without a preceding \\tagmcbegin.",
                    )
                else:
                    top = mc_stack.pop()
                    if top["has_alt"]:
                        struct_alt_ranges[filepath].append((top["line"], cmd.line))
            elif cmd.name == "tagpdfsetup":
                kv = parse_keyval(cmd.args[0] if cmd.args else "")
                for k in sorted(kv.keys()):
                    if k in DEPRECATED_TAGPDF_KEYS:
                        _emit(
                            diags, project, config, "UA-TAG-003", filepath, cmd.line, cmd.col,
                            f"Deprecated pre-v1.0 tagpdf key '{k}' inside \\tagpdfsetup.",
                        )
            elif cmd.name in DEPRECATED_TAGPDF_CMDS:
                _emit(
                    diags, project, config, "UA-TAG-003", filepath, cmd.line, cmd.col,
                    f"Deprecated pre-v1.0 tagpdf command '\\{cmd.name}'.",
                )
            elif cmd.name in RAW_PDF_CMDS:
                _emit(
                    diags, project, config, "UA-TAG-004", filepath, cmd.line, cmd.col,
                    f"Raw PDF command '\\{cmd.name}' may inject untagged PDF operators or alter catalog.",
                )

        for unclosed in struct_stack:
            _emit(
                diags, project, config, "UA-TAG-001", filepath, unclosed["line"], unclosed["col"],
                "Unclosed \\tagstructbegin (missing matching \\tagstructend before end of file).",
            )
        for unclosed in mc_stack:
            _emit(
                diags, project, config, "UA-TAG-002", filepath, unclosed["line"], unclosed["col"],
                "Unclosed \\tagmcbegin (missing matching \\tagmcend before end of file).",
            )

    def is_inside_alt_wrapper(filepath: str, line: int) -> bool:
        for start_l, end_l in struct_alt_ranges.get(filepath, []):
            if start_l <= line <= end_l:
                return True
        for ln in tag_wraps_by_file.get(filepath, []):
            if 0 <= (line - ln) <= 3:
                return True
        return False

    # 3. FIG family (UA-FIG-001 .. UA-FIG-005)
    custom_graphics = config.custom_graphics if config else {}
    for cmd in project.commands:
        if cmd.name == "includegraphics":
            kv = parse_keyval(cmd.opt_args[0] if cmd.opt_args else "")
            img_path = cmd.args[0] if cmd.args else ""
            is_artifact = ("artifact" in kv and kv["artifact"] != "false")
            if not is_artifact:
                non_artifact_graphics_by_file.setdefault(cmd.file, []).append(cmd.line)
                if "alt" not in kv:
                    if not is_inside_alt_wrapper(cmd.file, cmd.line):
                        _emit(
                            diags, project, config, "UA-FIG-001", cmd.file, cmd.line, cmd.col,
                            "\\includegraphics lacks 'alt={...}' or 'artifact' key.",
                        )
                else:
                    alt_str = kv["alt"] if isinstance(kv["alt"], str) else ""
                    if not alt_str.strip():
                        _emit(
                            diags, project, config, "UA-FIG-002", cmd.file, cmd.line, cmd.col,
                            "\\includegraphics has empty or whitespace-only 'alt={...}'.",
                        )
                    elif _is_placeholder_alt(alt_str, img_path):
                        _emit(
                            diags, project, config, "UA-FIG-003", cmd.file, cmd.line, cmd.col,
                            f"\\includegraphics uses placeholder/filename alt text: '{alt_str.strip()}'.",
                        )
        elif cmd.name in custom_graphics:
            spec = custom_graphics[cmd.name]
            p_idx = (spec.path_arg or 1) - 1
            img_path = cmd.args[p_idx] if 0 <= p_idx < len(cmd.args) else ""
            alt_val: Any = None
            is_artifact = False
            if spec.opt_alt:
                kv = parse_keyval(cmd.opt_args[0] if cmd.opt_args else "")
                is_artifact = ("artifact" in kv and kv["artifact"] != "false")
                alt_val = kv.get("alt")
            elif spec.alt_arg is not None:
                a_idx = spec.alt_arg - 1
                alt_val = cmd.args[a_idx] if 0 <= a_idx < len(cmd.args) else None

            if not is_artifact:
                non_artifact_graphics_by_file.setdefault(cmd.file, []).append(cmd.line)
                if alt_val is None:
                    if not is_inside_alt_wrapper(cmd.file, cmd.line):
                        _emit(
                            diags, project, config, "UA-FIG-001", cmd.file, cmd.line, cmd.col,
                            f"Custom graphic macro '\\{cmd.name}' is missing required alt text argument.",
                        )
                elif not str(alt_val).strip():
                    _emit(
                        diags, project, config, "UA-FIG-002", cmd.file, cmd.line, cmd.col,
                        f"Custom graphic macro '\\{cmd.name}' has empty alt text.",
                    )
                elif _is_placeholder_alt(str(alt_val), img_path):
                    _emit(
                        diags, project, config, "UA-FIG-003", cmd.file, cmd.line, cmd.col,
                        f"Custom graphic macro '\\{cmd.name}' uses placeholder alt text: '{str(alt_val).strip()}'.",
                    )

    for env in project.environments:
        if env.name in DRAWING_ENVS:
            kv = parse_keyval(env.opt_args[0] if env.opt_args else "")
            is_artifact = ("artifact" in kv and kv["artifact"] != "false")
            has_opt_alt = isinstance(kv.get("alt"), str) and bool(kv["alt"].strip())
            if not is_artifact:
                non_artifact_graphics_by_file.setdefault(env.file, []).append(env.line)
            if not is_artifact and not has_opt_alt and not is_inside_alt_wrapper(env.file, env.line):
                _emit(
                    diags, project, config, "UA-FIG-004", env.file, env.line, env.col,
                    f"Drawing environment '{env.name}' lacks alt text or artifact tagging wrapper.",
                )

    for env in project.environments:
        if env.name in ("figure", "figure*"):
            has_graphic = any(env.line <= gln <= env.end_line for gln in non_artifact_graphics_by_file.get(env.file, []))
            has_caption = any(env.line <= c.line <= env.end_line for c in captions_by_file.get(env.file, []))
            if has_graphic and not has_caption:
                _emit(
                    diags, project, config, "UA-FIG-005", env.file, env.line, env.col,
                    f"Non-artifact '{env.name}' environment contains graphic(s) without \\caption.",
                )

    # 4. TAB family (UA-TAB-001 .. UA-TAB-005)
    table_floats_by_file: dict[str, list[Any]] = {}
    for env in project.environments:
        if env.name in ("table", "table*"):
            table_floats_by_file.setdefault(env.file, []).append(env)

    def find_enclosing_table_float(env: Any) -> Any:
        for fl in table_floats_by_file.get(env.file, []):
            if env.line >= fl.line and env.end_line <= fl.end_line:
                return fl
        return None

    def find_active_table_setup(env: Any, enclosing_float: Any) -> dict[str, Any] | None:
        best = None
        min_line = enclosing_float.line if enclosing_float else max(1, env.line - 5)
        for s in table_setups_by_file.get(env.file, []):
            if min_line <= s["line"] <= env.line:
                best = s
        return best or preamble_table_setup

    for env in project.environments:
        if _is_table_env(env.name, config):
            is_nested = any(_is_table_env(p, config) for p in env.parent_envs)
            enclosing_float = find_enclosing_table_float(env)
            setup = find_active_table_setup(env, enclosing_float)

            if is_nested:
                _emit(
                    diags, project, config, "UA-TAB-004", env.file, env.line, env.col,
                    f"Nested '{env.name}' inside another table environment breaks simple table tagging.",
                )
            elif env.in_author_or_title:
                if not (setup and setup["presentation"]):
                    _emit(
                        diags, project, config, "UA-TAB-005", env.file, env.line, env.col,
                        f"Layout '{env.name}' inside \\author/\\title/titlepage lacks table/tagging=presentation.",
                    )
            else:
                if setup is None:
                    _emit(
                        diags, project, config, "UA-TAB-001", env.file, env.line, env.col,
                        f"Table environment '{env.name}' lacks nearby \\tagpdfsetup{{table/header-rows=...}} or presentation declaration.",
                    )
                else:
                    cap_start = enclosing_float.line if enclosing_float else env.line
                    cap_end = enclosing_float.end_line if enclosing_float else env.end_line
                    has_caption = any(cap_start <= c.line <= cap_end for c in captions_by_file.get(env.file, []))
                    if (
                        has_caption
                        and not setup["presentation"]
                        and str(setup["header_rows"] or "") == "0"
                        and (not setup["header_cols"] or str(setup["header_cols"]) == "0")
                    ):
                        _emit(
                            diags, project, config, "UA-TAB-002", env.file, env.line, env.col,
                            f"Captioned data table '{env.name}' specifies table/header-rows=0 without header columns.",
                        )

            doc = project.docs_by_file.get(env.file)
            if doc:
                for cmd in doc.commands:
                    if cmd.name in ("multicolumn", "multirow") and env.line <= cmd.line <= env.end_line:
                        _emit(
                            diags, project, config, "UA-TAB-003", cmd.file, cmd.line, cmd.col,
                            f"Table '{env.name}' uses \\{cmd.name}; audit compiled cell header scopes.",
                        )
                        break

    # 5. STR family (UA-STR-001 .. UA-STR-006)
    prev_heading_level: int | None = None
    prev_heading_name: str | None = None

    for cmd in project.commands:
        if cmd.name in HEADING_LEVELS:
            hlevel = HEADING_LEVELS[cmd.name]
            title_arg = (cmd.args[0] if cmd.args else "").strip()
            if not title_arg:
                _emit(
                    diags, project, config, "UA-STR-002", cmd.file, cmd.line, cmd.col,
                    f"Sectioning command '\\{cmd.name}' has an empty title.",
                )
            if prev_heading_level is not None and hlevel > prev_heading_level + 1:
                _emit(
                    diags, project, config, "UA-STR-001", cmd.file, cmd.line, cmd.col,
                    f"Skipped heading level: jumped from \\{prev_heading_name} to \\{cmd.name}.",
                )
            prev_heading_level = hlevel
            prev_heading_name = cmd.name
        elif cmd.name == "href":
            anchor = (cmd.args[1] if len(cmd.args) >= 2 else "").strip()
            anchor_norm = re.sub(r"[.,:;!?]+$", "", anchor.lower())
            if (
                not anchor_norm
                or anchor_norm in GENERIC_LINK_TEXT
                or anchor_norm.startswith(("http://", "https://", "www."))
            ):
                _emit(
                    diags, project, config, "UA-STR-004", cmd.file, cmd.line, cmd.col,
                    f"\\href uses non-descriptive or bare-URL link text: '{anchor}'.",
                )
        elif cmd.name == "textcolor":
            if not cmd.in_semantic_emphasis:
                _emit(
                    diags, project, config, "UA-STR-006", cmd.file, cmd.line, cmd.col,
                    "\\textcolor used without a semantic emphasis wrapper (\\emph, \\textbf, heading, or caption).",
                )

    for dm in project.dollar_display_math:
        _emit(
            diags, project, config, "UA-STR-003", dm["file"], dm["line"], dm["col"],
            "Plain-TeX $$...$$ display math bypasses LaTeX math tagging hooks.",
        )

    for ph in project.pseudo_headings:
        _emit(
            diags, project, config, "UA-STR-005", ph["file"], ph["line"], ph["col"],
            "Standalone visual pseudo-heading detected (\\noindent with bold + large font size).",
        )

    return diags
