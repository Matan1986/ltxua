"""test_ltxua.py — Pure-stdlib deterministic unit & integration test suite for ltxua v0.1.0."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest

from ref_python.ltxua_ref import cli, config as cfgmod, lexer, post as post_mod, project as project_mod, report as report_mod, rules_static, statusdb as statusdb_mod

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FIXTURES_DIR = os.path.join(REPO_ROOT, "tests", "fixtures")


def _base_doc(body: str = "", meta: str | None = None, preamble: str = "", before_meta: str = "") -> str:
    if meta is None:
        meta = (
            "\\DocumentMetadata{\n"
            "  lang=en-US,\n"
            "  pdfversion=2.0,\n"
            "  pdfstandard=ua-2,\n"
            "  tagging=on,\n"
            "  tagging-setup={math/setup=mathml-SE}\n"
            "}\n"
        )
    return (
        f"{before_meta}{meta}"
        "\\documentclass{article}\n"
        "\\usepackage{graphicx}\n"
        "\\usepackage{amsmath}\n"
        "\\usepackage{hyperref}\n"
        "\\usepackage{xcolor}\n"
        f"{preamble}\n"
        "\\title{Test Document}\n"
        "\\hypersetup{pdftitle={Test Document}}\n"
        "\\begin{document}\n"
        f"{body}\n"
        "\\end{document}\n"
    )


class TestLtxuaStaticRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.statusdb = statusdb_mod.discover_default()
        cls.config = cfgmod.default_config()

    def _lint_text(self, text: str, cfg: cfgmod.LtxuaConfig | None = None, db: statusdb_mod.StatusDB | None = None) -> list[dict]:
        use_cfg = cfg or self.config
        use_db = db or self.statusdb
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "main.tex")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
            proj, err = project_mod.load_project(path, use_cfg)
            self.assertIsNone(err)
            assert proj is not None
            return rules_static.run(proj, use_db, use_cfg)

    def _rule_ids(self, diags: list[dict]) -> list[str]:
        return [d["rule_id"] for d in diags]

    # --- META family (UA-META-001 .. UA-META-006) ---
    def test_ua_meta_001_missing_documentmetadata(self) -> None:
        bad = _base_doc(meta="")
        good = _base_doc()
        self.assertIn("UA-META-001", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-META-001", self._rule_ids(self._lint_text(good)))

    def test_ua_meta_002_documentmetadata_after_documentclass(self) -> None:
        bad = (
            "\\documentclass{article}\n"
            "\\DocumentMetadata{lang=en-US, pdfversion=2.0, pdfstandard=ua-2, tagging=on}\n"
            "\\title{T}\n\\begin{document}\nHello.\n\\end{document}\n"
        )
        good = _base_doc()
        self.assertIn("UA-META-002", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-META-002", self._rule_ids(self._lint_text(good)))

    def test_ua_meta_003_tagging_not_enabled(self) -> None:
        bad = _base_doc(meta="\\DocumentMetadata{lang=en-US, pdfversion=2.0, pdfstandard=ua-2, tagging=off}\n")
        good = _base_doc()
        self.assertIn("UA-META-003", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-META-003", self._rule_ids(self._lint_text(good)))

    def test_ua_meta_004_invalid_or_missing_bcp47_lang(self) -> None:
        bad1 = _base_doc(meta="\\DocumentMetadata{pdfversion=2.0, pdfstandard=ua-2, tagging=on}\n")
        bad2 = _base_doc(meta="\\DocumentMetadata{lang=english, pdfversion=2.0, pdfstandard=ua-2, tagging=on}\n")
        good = _base_doc(meta="\\DocumentMetadata{lang=zh-Hans, pdfversion=2.0, pdfstandard=ua-2, tagging=on}\n")
        self.assertIn("UA-META-004", self._rule_ids(self._lint_text(bad1)))
        self.assertIn("UA-META-004", self._rule_ids(self._lint_text(bad2)))
        self.assertNotIn("UA-META-004", self._rule_ids(self._lint_text(good)))

    def test_ua_meta_005_pdfstandard_version_and_title(self) -> None:
        bad_std = _base_doc(meta="\\DocumentMetadata{lang=en, pdfversion=1.7, tagging=on}\n")
        bad_title = (
            "\\DocumentMetadata{lang=en, pdfversion=2.0, pdfstandard=ua-2, tagging=on}\n"
            "\\documentclass{article}\n\\begin{document}\nHi\n\\end{document}\n"
        )
        good = _base_doc()
        self.assertIn("UA-META-005", self._rule_ids(self._lint_text(bad_std)))
        self.assertIn("UA-META-005", self._rule_ids(self._lint_text(bad_title)))
        self.assertNotIn("UA-META-005", self._rule_ids(self._lint_text(good)))

    def test_ua_meta_006_math_without_mathml_setup(self) -> None:
        bad = _base_doc(
            meta="\\DocumentMetadata{lang=en, pdfversion=2.0, pdfstandard=ua-2, tagging=on}\n",
            body="Inline math $x+1=2$.\n",
        )
        good_no_math = _base_doc(
            meta="\\DocumentMetadata{lang=en, pdfversion=2.0, pdfstandard=ua-2, tagging=on}\n",
            body="Price is \\$10 only.\n",
        )
        good_with_setup = _base_doc(body="Inline math $x+1=2$.\n")
        self.assertIn("UA-META-006", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-META-006", self._rule_ids(self._lint_text(good_no_math)))
        self.assertNotIn("UA-META-006", self._rule_ids(self._lint_text(good_with_setup)))

    # --- PKG family (UA-PKG-001 .. UA-PKG-005) ---
    def test_ua_pkg_001_incompatible_and_no_support(self) -> None:
        bad = _base_doc(preamble="\\usepackage{titlesec}\n\\usepackage{subfig}\n")
        good = _base_doc(preamble="\\usepackage{booktabs}\n")
        bad_ids = self._rule_ids(self._lint_text(bad))
        self.assertEqual(bad_ids.count("UA-PKG-001"), 2)
        self.assertNotIn("UA-PKG-001", self._rule_ids(self._lint_text(good)))

    def test_ua_pkg_002_partially_compatible(self) -> None:
        bad = _base_doc(preamble="\\usepackage{fancyhdr}\n")
        good = _base_doc(preamble="\\usepackage{geometry}\n")
        self.assertIn("UA-PKG-002", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-PKG-002", self._rule_ids(self._lint_text(good)))

    def test_ua_pkg_003_unknown_package(self) -> None:
        bad = _base_doc(preamble="\\usepackage{unknownpkg,mycustomunlistedpkg}\n")
        good = _base_doc(preamble="\\usepackage{booktabs}\n")
        self.assertEqual(self._rule_ids(self._lint_text(bad)).count("UA-PKG-003"), 2)
        self.assertNotIn("UA-PKG-003", self._rule_ids(self._lint_text(good)))

    def test_ua_pkg_004_legacy_accessibility_and_raw_tagpdf(self) -> None:
        bad1 = _base_doc(preamble="\\usepackage{axessibility}\n")
        bad2 = _base_doc(meta="", preamble="\\usepackage{tagpdf}\n")
        good = _base_doc()
        self.assertIn("UA-PKG-004", self._rule_ids(self._lint_text(bad1)))
        self.assertIn("UA-PKG-004", self._rule_ids(self._lint_text(bad2)))
        self.assertNotIn("UA-PKG-004", self._rule_ids(self._lint_text(good)))

    def test_ua_pkg_005_pdflatex_magic_and_pdftex_packages(self) -> None:
        bad_magic = _base_doc(before_meta="% !TeX program = pdflatex\n", body="$x^2$")
        bad_pkg = _base_doc(preamble="\\usepackage[utf8]{inputenc}\n\\usepackage[T1]{fontenc}\n")
        good = _base_doc(before_meta="% !TeX program = lualatex\n", preamble="\\usepackage{fontspec}\n")
        self.assertIn("UA-PKG-005", self._rule_ids(self._lint_text(bad_magic)))
        self.assertEqual(self._rule_ids(self._lint_text(bad_pkg)).count("UA-PKG-005"), 2)
        self.assertNotIn("UA-PKG-005", self._rule_ids(self._lint_text(good)))

    def test_statusdb_yaml_subset_parser(self) -> None:
        yaml_text = (
            "# Sample YAML subset\n"
            "myyamlpkg:\n"
            "  kind: package\n"
            "  status: currently-incompatible\n"
            "  note: \"Breaks tagging sockets\"\n"
            "goodyamlpkg:\n"
            "  status: compatible\n"
        )
        entries = statusdb_mod.parse_yaml_subset(yaml_text)
        self.assertEqual(entries["myyamlpkg"].status, "currently-incompatible")
        self.assertEqual(entries["myyamlpkg"].note, "Breaks tagging sockets")
        self.assertEqual(entries["goodyamlpkg"].status, "compatible")

    # --- FIG family (UA-FIG-001 .. UA-FIG-005) ---
    def test_ua_fig_001_missing_alt_or_artifact(self) -> None:
        bad = _base_doc(body="\\includegraphics[width=0.5\\linewidth]{a.png}\n")
        good_alt = _base_doc(body="\\includegraphics[alt={Bar chart of monthly throughput}]{a.png}\n")
        good_art = _base_doc(body="\\includegraphics[artifact]{ornament.png}\n")
        good_wrap = _base_doc(
            body="\\tagstructbegin{tag=Figure, alt={Wrapped diagram}}\n\\includegraphics{a.png}\n\\tagstructend\n"
        )
        self.assertIn("UA-FIG-001", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-FIG-001", self._rule_ids(self._lint_text(good_alt)))
        self.assertNotIn("UA-FIG-001", self._rule_ids(self._lint_text(good_art)))
        self.assertNotIn("UA-FIG-001", self._rule_ids(self._lint_text(good_wrap)))

    def test_ua_fig_002_empty_alt(self) -> None:
        bad = _base_doc(body="\\includegraphics[alt={   }]{a.png}\n")
        good = _base_doc(body="\\includegraphics[alt={Measured thermal profile}]{a.png}\n")
        self.assertIn("UA-FIG-002", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-FIG-002", self._rule_ids(self._lint_text(good)))

    def test_ua_fig_003_placeholder_alt(self) -> None:
        bad1 = _base_doc(body="\\includegraphics[alt={fig1.png}]{fig1.png}\n")
        bad2 = _base_doc(body="\\includegraphics[alt={TODO: describe plot}]{p.pdf}\n")
        bad3 = _base_doc(body="\\includegraphics[alt={image}]{x.jpg}\n")
        good = _base_doc(body="\\includegraphics[alt={Scatter plot of latency vs concurrency}]{p.pdf}\n")
        self.assertIn("UA-FIG-003", self._rule_ids(self._lint_text(bad1)))
        self.assertIn("UA-FIG-003", self._rule_ids(self._lint_text(bad2)))
        self.assertIn("UA-FIG-003", self._rule_ids(self._lint_text(bad3)))
        self.assertNotIn("UA-FIG-003", self._rule_ids(self._lint_text(good)))

    def test_ua_fig_004_tikzpicture_wrapper(self) -> None:
        bad = _base_doc(body="\\begin{tikzpicture}\n\\draw (0,0)--(1,1);\n\\end{tikzpicture}\n")
        good_wrap = _base_doc(
            body="\\tagstructbegin{tag=Figure, alt={Unit diagonal segment}}\n"
                 "\\begin{tikzpicture}\n\\draw (0,0)--(1,1);\n\\end{tikzpicture}\n\\tagstructend\n"
        )
        good_opt = _base_doc(body="\\begin{tikzpicture}[alt={Unit diagonal segment}]\n\\draw (0,0)--(1,1);\n\\end{tikzpicture}\n")
        self.assertIn("UA-FIG-004", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-FIG-004", self._rule_ids(self._lint_text(good_wrap)))
        self.assertNotIn("UA-FIG-004", self._rule_ids(self._lint_text(good_opt)))

    def test_ua_fig_005_figure_missing_caption(self) -> None:
        bad = _base_doc(body="\\begin{figure}\n\\includegraphics[alt={Spectrum plot}]{s.pdf}\n\\end{figure}\n")
        good_cap = _base_doc(
            body="\\begin{figure}\n\\includegraphics[alt={Spectrum plot}]{s.pdf}\n\\caption{Spectrum.}\n\\end{figure}\n"
        )
        good_art = _base_doc(body="\\begin{figure}\n\\includegraphics[artifact]{rule.pdf}\n\\end{figure}\n")
        self.assertIn("UA-FIG-005", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-FIG-005", self._rule_ids(self._lint_text(good_cap)))
        self.assertNotIn("UA-FIG-005", self._rule_ids(self._lint_text(good_art)))

    # --- TAB family (UA-TAB-001 .. UA-TAB-005) ---
    def test_ua_tab_001_missing_table_header_setup(self) -> None:
        bad = _base_doc(body="\\begin{tabular}{ll}\nA & B \\\\\n\\end{tabular}\n")
        good_local = _base_doc(body="\\tagpdfsetup{table/header-rows={1}}\n\\begin{tabular}{ll}\nA & B \\\\\n\\end{tabular}\n")
        good_preamble = _base_doc(preamble="\\tagpdfsetup{table/header-rows={1}}\n", body="\\begin{tabular}{ll}\nA & B \\\\\n\\end{tabular}\n")
        self.assertIn("UA-TAB-001", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-TAB-001", self._rule_ids(self._lint_text(good_local)))
        self.assertNotIn("UA-TAB-001", self._rule_ids(self._lint_text(good_preamble)))

    def test_ua_tab_002_zero_header_rows_on_captioned_table(self) -> None:
        bad = _base_doc(
            body="\\begin{table}\n\\tagpdfsetup{table/header-rows=0}\n\\caption{Results}\n"
                 "\\begin{tabular}{ll}\nA & 1 \\\\\n\\end{tabular}\n\\end{table}\n"
        )
        good_col = _base_doc(
            body="\\begin{table}\n\\tagpdfsetup{table/header-rows=0, table/header-columns={1}}\n\\caption{Results}\n"
                 "\\begin{tabular}{ll}\nA & 1 \\\\\n\\end{tabular}\n\\end{table}\n"
        )
        self.assertIn("UA-TAB-002", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-TAB-002", self._rule_ids(self._lint_text(good_col)))

    def test_ua_tab_003_multicolumn_and_multirow(self) -> None:
        bad = _base_doc(
            body="\\tagpdfsetup{table/header-rows={1}}\n\\begin{tabular}{ll}\n"
                 "\\multicolumn{2}{c}{Span} \\\\\nA & B \\\\\n\\end{tabular}\n"
        )
        good = _base_doc(body="\\tagpdfsetup{table/header-rows={1}}\n\\begin{tabular}{ll}\nA & B \\\\\n\\end{tabular}\n")
        self.assertIn("UA-TAB-003", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-TAB-003", self._rule_ids(self._lint_text(good)))

    def test_ua_tab_004_nested_tabular(self) -> None:
        bad = _base_doc(
            body="\\tagpdfsetup{table/header-rows={1}}\n\\begin{tabular}{ll}\n"
                 "X & \\begin{tabular}{c} Y \\end{tabular} \\\\\n\\end{tabular}\n"
        )
        good = _base_doc(body="\\tagpdfsetup{table/header-rows={1}}\n\\begin{tabular}{ll}\nX & Y \\\\\n\\end{tabular}\n")
        self.assertIn("UA-TAB-004", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-TAB-004", self._rule_ids(self._lint_text(good)))

    def test_ua_tab_005_author_layout_tabular(self) -> None:
        bad = _base_doc(preamble="\\author{\\begin{tabular}{c} A \\end{tabular}}\n")
        good = _base_doc(preamble="\\tagpdfsetup{table/tagging=presentation}\n\\author{\\begin{tabular}{c} A \\end{tabular}}\n")
        self.assertIn("UA-TAB-005", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-TAB-005", self._rule_ids(self._lint_text(good)))

    # --- STR family (UA-STR-001 .. UA-STR-006) ---
    def test_ua_str_001_skipped_heading_level(self) -> None:
        bad = _base_doc(body="\\section{One}\n\\subsubsection{Skip}\n")
        good = _base_doc(body="\\section{One}\n\\subsection{Two}\n\\subsubsection{Three}\n\\section{Back}\n")
        self.assertIn("UA-STR-001", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-STR-001", self._rule_ids(self._lint_text(good)))

    def test_ua_str_002_empty_section_heading(self) -> None:
        bad = _base_doc(body="\\section{  }\n")
        good = _base_doc(body="\\section{Methods}\n")
        self.assertIn("UA-STR-002", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-STR-002", self._rule_ids(self._lint_text(good)))

    def test_ua_str_003_plain_tex_double_dollar(self) -> None:
        bad = _base_doc(body="$$x^2 + y^2 = 1$$\n")
        good = _base_doc(body="\\[x^2 + y^2 = 1\\]\n")
        self.assertIn("UA-STR-003", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-STR-003", self._rule_ids(self._lint_text(good)))

    def test_ua_str_004_non_descriptive_href(self) -> None:
        bad1 = _base_doc(body="\\href{https://example.org}{click here}\n")
        bad2 = _base_doc(body="\\href{https://example.org}{https://example.org}\n")
        good = _base_doc(body="\\href{https://example.org}{ISO 14289-2 specification guide}\n")
        self.assertIn("UA-STR-004", self._rule_ids(self._lint_text(bad1)))
        self.assertIn("UA-STR-004", self._rule_ids(self._lint_text(bad2)))
        self.assertNotIn("UA-STR-004", self._rule_ids(self._lint_text(good)))

    def test_ua_str_005_visual_pseudo_heading(self) -> None:
        bad = _base_doc(body="\\noindent\\textbf{\\Large Appendix Notes}\n")
        good = _base_doc(body="\\section{Appendix Notes}\n")
        self.assertIn("UA-STR-005", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-STR-005", self._rule_ids(self._lint_text(good)))

    def test_ua_str_006_color_only_emphasis(self) -> None:
        bad = _base_doc(body="Status: \\textcolor{red}{failed}.\n")
        good = _base_doc(body="Status: \\textbf{\\textcolor{red}{failed}}.\n")
        self.assertIn("UA-STR-006", self._rule_ids(self._lint_text(bad)))
        self.assertNotIn("UA-STR-006", self._rule_ids(self._lint_text(good)))

    # --- TAG family (UA-TAG-001 .. UA-TAG-004) ---
    def test_ua_tag_001_unbalanced_tagstruct(self) -> None:
        bad_open = _base_doc(body="\\tagstructbegin{tag=Div}\nHello\n")
        bad_close = _base_doc(body="\\tagstructend\n")
        good = _base_doc(body="\\tagstructbegin{tag=Div}\nHello\n\\tagstructend\n")
        self.assertIn("UA-TAG-001", self._rule_ids(self._lint_text(bad_open)))
        self.assertIn("UA-TAG-001", self._rule_ids(self._lint_text(bad_close)))
        self.assertNotIn("UA-TAG-001", self._rule_ids(self._lint_text(good)))

    def test_ua_tag_002_unbalanced_tagmc(self) -> None:
        bad_open = _base_doc(body="\\tagmcbegin{tag=P}\nHello\n")
        bad_close = _base_doc(body="\\tagmcend\n")
        good = _base_doc(body="\\tagmcbegin{tag=P}\nHello\n\\tagmcend\n")
        self.assertIn("UA-TAG-002", self._rule_ids(self._lint_text(bad_open)))
        self.assertIn("UA-TAG-002", self._rule_ids(self._lint_text(bad_close)))
        self.assertNotIn("UA-TAG-002", self._rule_ids(self._lint_text(good)))

    def test_ua_tag_003_deprecated_tagpdf_keys_and_cmds(self) -> None:
        bad1 = _base_doc(body="\\tagpdfsetup{uncompress}\n")
        bad2 = _base_doc(body="\\tagpdfparaOn\n")
        good = _base_doc(body="\\tagpdfsetup{table/header-rows={1}}\n")
        self.assertIn("UA-TAG-003", self._rule_ids(self._lint_text(bad1)))
        self.assertIn("UA-TAG-003", self._rule_ids(self._lint_text(bad2)))
        self.assertNotIn("UA-TAG-003", self._rule_ids(self._lint_text(good)))

    def test_ua_tag_004_raw_pdf_injection(self) -> None:
        bad1 = _base_doc(body="\\pdfliteral{q 0 0 1 rg Q}\n")
        bad2 = _base_doc(body="\\special{pdf: literal q}\n")
        bad3 = _base_doc(body="\\pdfcatalog{/Lang (en)}\n")
        good = _base_doc(body="Standard tagged text.\n")
        self.assertIn("UA-TAG-004", self._rule_ids(self._lint_text(bad1)))
        self.assertIn("UA-TAG-004", self._rule_ids(self._lint_text(bad2)))
        self.assertIn("UA-TAG-004", self._rule_ids(self._lint_text(bad3)))
        self.assertNotIn("UA-TAG-004", self._rule_ids(self._lint_text(good)))


class TestLexerPragmasConfigAndProject(unittest.TestCase):
    def test_nested_and_escaped_braces_in_keyval(self) -> None:
        raw = r"width=0.8\linewidth, alt={Plot of $f(x)=\{a,b\}$ over $[0,1]$}, keepaspectratio"
        kv = lexer.parse_keyval(raw)
        self.assertEqual(kv["width"], r"0.8\linewidth")
        self.assertEqual(kv["alt"], r"Plot of $f(x)=\{a,b\}$ over $[0,1]$")
        self.assertIs(kv["keepaspectratio"], True)

    def test_escaped_percent_does_not_truncate_line(self) -> None:
        doc = lexer.tokenize(r"Rate is 95\% with \href{https://example.org}{click here}", "t.tex")
        names = [c.name for c in doc.commands]
        self.assertIn("href", names)

    def test_inline_and_block_pragmas(self) -> None:
        text = _base_doc(
            body=(
                "% ltxua: disable-next-line=UA-FIG-001\n"
                "\\includegraphics{a.png}\n"
                "\\includegraphics{b.png} % ltxua: disable=UA-FIG-001\n"
                "% ltxua: disable=UA-STR-004\n"
                "\\href{https://example.org}{click here}\n"
                "% ltxua: enable=UA-STR-004\n"
                "\\href{https://example.org}{here}\n"
            )
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "p.tex")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(text)
            proj, _ = project_mod.load_project(p)
            assert proj is not None
            diags = rules_static.run(proj, statusdb_mod.discover_default(), cfgmod.default_config())
            ids = [d["rule_id"] for d in diags]
            self.assertNotIn("UA-FIG-001", ids)
            self.assertEqual(ids.count("UA-STR-004"), 1)

    def test_custom_graphics_macro_config_and_failures(self) -> None:
        cfg = cfgmod.normalize_config({"custom_graphics": {"myfig": {"alt_arg": 2, "path_arg": 1}}})
        text = _base_doc(
            body=(
                "\\myfig{ok.pdf}{Clear experimental curve}\n"
                "\\myfig{empty.pdf}{  }\n"
                "\\myfig{fig2.png}{fig2.png}\n"
                "\\myfig{missing.pdf}\n"
            )
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "m.tex")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(text)
            proj, _ = project_mod.load_project(p, cfg)
            assert proj is not None
            diags = rules_static.run(proj, statusdb_mod.discover_default(), cfg)
            ids = [d["rule_id"] for d in diags]
            self.assertEqual(ids.count("UA-FIG-001"), 1)
            self.assertEqual(ids.count("UA-FIG-002"), 1)
            self.assertEqual(ids.count("UA-FIG-003"), 1)

    def test_custom_tables_and_severity_overrides(self) -> None:
        cfg = cfgmod.normalize_config(
            {
                "custom_tables": ["mytabular"],
                "disabled_rules": ["UA-STR-006"],
                "severity_overrides": {"UA-TAB-001": "error"},
            }
        )
        text = _base_doc(
            body="\\textcolor{red}{Muted}\n\\begin{mytabular}{ll}\nA & B \\\\\n\\end{mytabular}\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "t.tex")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(text)
            proj, _ = project_mod.load_project(p, cfg)
            assert proj is not None
            diags = rules_static.run(proj, statusdb_mod.discover_default(), cfg)
            self.assertEqual(len(diags), 1)
            self.assertEqual(diags[0]["rule_id"], "UA-TAB-001")
            self.assertEqual(diags[0]["severity"], "error")

    def test_cyclic_input_terminates_safely(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            a = os.path.join(tmp, "a.tex")
            b = os.path.join(tmp, "b.tex")
            with open(a, "w", encoding="utf-8") as fh:
                fh.write(_base_doc(body="\\input{b}\n"))
            with open(b, "w", encoding="utf-8") as fh:
                fh.write("\\section{Loop}\n\\input{a}\n")
            proj, err = project_mod.load_project(a)
            self.assertIsNone(err)
            assert proj is not None
            self.assertEqual(len(proj.files), 2)

    def test_import_subdir_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sub = os.path.join(tmp, "chapters")
            os.makedirs(sub)
            main = os.path.join(tmp, "main.tex")
            ch1 = os.path.join(sub, "ch1.tex")
            with open(main, "w", encoding="utf-8") as fh:
                fh.write(_base_doc(preamble="\\usepackage{import}\n", body="\\import{chapters/}{ch1}\n"))
            with open(ch1, "w", encoding="utf-8") as fh:
                fh.write("\\includegraphics{missing.png}\n")
            proj, err = project_mod.load_project(main)
            self.assertIsNone(err)
            assert proj is not None
            diags = rules_static.run(proj, statusdb_mod.discover_default(), cfgmod.default_config())
            self.assertEqual([d["rule_id"] for d in diags], ["UA-FIG-001"])
            self.assertTrue(diags[0]["file"].endswith("chapters/ch1.tex"))


class TestPostCompileCorrelation(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.doc_path = os.path.join(FIXTURES_DIR, "post_compile", "doc.tex")
        cls.log_path = os.path.join(FIXTURES_DIR, "post_compile", "doc.log")
        cls.tags_path = os.path.join(FIXTURES_DIR, "post_compile", "doc_tags.xml")
        cls.verapdf_path = os.path.join(FIXTURES_DIR, "post_compile", "doc_verapdf.json")
        proj, err = project_mod.load_project(cls.doc_path)
        assert err is None and proj is not None
        cls.project = proj

    def test_ua_post_001_and_002_log_parsing(self) -> None:
        opts = cfgmod.CliOptions(command="audit", target=self.doc_path, log=self.log_path)
        diags, err = post_mod.run(self.project, opts, cfgmod.default_config())
        self.assertIsNone(err)
        assert diags is not None
        post1 = [d for d in diags if d["rule_id"] == "UA-POST-001"]
        post2 = [d for d in diags if d["rule_id"] == "UA-POST-002"]
        self.assertEqual(len(post1), 2)
        self.assertEqual({d["confidence"] for d in post1}, {"exact", "approximate"})
        self.assertEqual(len(post2), 1)
        self.assertEqual(post2[0]["line"], 46)
        self.assertEqual(post2[0]["confidence"], "exact")

    def test_ua_post_001_002_clean_log_negative(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clean_log = os.path.join(tmp, "clean.log")
            with open(clean_log, "w", encoding="utf-8") as fh:
                fh.write("This is LuaHBTeX\n(./doc.tex\nPackage tagpdf Info: OK\n)\nOutput written on doc.pdf.\n")
            opts = cfgmod.CliOptions(command="audit", target=self.doc_path, log=clean_log)
            diags, err = post_mod.run(self.project, opts, cfgmod.default_config())
            self.assertIsNone(err)
            self.assertEqual(diags, [])

    def test_ua_post_003_and_004_tags_xml_exact_and_approximate(self) -> None:
        opts = cfgmod.CliOptions(command="audit", target=self.doc_path, tags=self.tags_path)
        diags, err = post_mod.run(self.project, opts, cfgmod.default_config())
        self.assertIsNone(err)
        assert diags is not None
        post3 = [d for d in diags if d["rule_id"] == "UA-POST-003"]
        post4 = [d for d in diags if d["rule_id"] == "UA-POST-004"]
        # Expect: Figure #1 (exact caption match), Figure #2 (approximate seq), Table #1 (exact), Formula #1 (approximate)
        self.assertEqual(len(post3), 4)
        self.assertEqual({d["confidence"] for d in post3}, {"exact", "approximate"})
        # Expect: missing Document Title (exact), H1 -> H3 heading skip (exact text match)
        self.assertEqual(len(post4), 2)
        self.assertTrue(all(d["confidence"] == "exact" for d in post4))

    def test_ua_post_003_004_clean_xml_negative(self) -> None:
        clean_xml = (
            '<?xml version="1.0"?>'
            '<StructTreeRoot><Document Lang="en-US" Title="Clean">'
            '<H1>Experimental Setup</H1><H2>Sub</H2>'
            '<Figure Alt="Valid alt"/><Table><TR><TH>Col</TH></TR></Table>'
            '<Formula AF="eq1.mml">x</Formula>'
            '</Document></StructTreeRoot>'
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "clean.xml")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(clean_xml)
            opts = cfgmod.CliOptions(command="audit", target=self.doc_path, tags=p)
            diags, err = post_mod.run(self.project, opts, cfgmod.default_config())
            self.assertIsNone(err)
            self.assertEqual(diags, [])

    def test_ua_post_005_verapdf_json_and_passed_ignored(self) -> None:
        opts = cfgmod.CliOptions(command="audit", target=self.doc_path, verapdf=self.verapdf_path)
        diags, err = post_mod.run(self.project, opts, cfgmod.default_config())
        self.assertIsNone(err)
        assert diags is not None
        self.assertEqual(len(diags), 3)
        self.assertTrue(all(d["rule_id"] == "UA-POST-005" for d in diags))
        self.assertEqual({d["confidence"] for d in diags}, {"exact", "approximate"})

    def test_ua_post_005_compliant_verapdf_negative(self) -> None:
        clean_json = {"report": {"jobs": [{"validationResult": {"compliant": True, "details": {"ruleSummaries": []}}}]}}
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "ok.json")
            with open(p, "w", encoding="utf-8") as fh:
                json.dump(clean_json, fh)
            opts = cfgmod.CliOptions(command="audit", target=self.doc_path, verapdf=p)
            diags, err = post_mod.run(self.project, opts, cfgmod.default_config())
            self.assertIsNone(err)
            self.assertEqual(diags, [])


class TestFixturesCliAndFormatters(unittest.TestCase):
    def _invoke(self, argv: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        code = cli.run_cli(argv, stdout=out, stderr=err)
        return code, out.getvalue(), err.getvalue()

    def test_fixture_clean_ua2_zero_diagnostics(self) -> None:
        target = os.path.join(FIXTURES_DIR, "clean_ua2", "main.tex")
        code, out, err = self._invoke(["check", "--format=json", target])
        self.assertEqual(code, 0, msg=err)
        data = json.loads(out)
        self.assertEqual(data["summary"]["total"], 0)

    def test_fixture_preamble_split_zero_false_meta_001(self) -> None:
        target = os.path.join(FIXTURES_DIR, "preamble_split", "main.tex")
        code, out, err = self._invoke(["check", "--format=json", target])
        self.assertEqual(code, 0, msg=err)
        data = json.loads(out)
        self.assertEqual(data["summary"]["total"], 0)

    def test_fixture_tricky_traps_with_lua_and_json_configs(self) -> None:
        target = os.path.join(FIXTURES_DIR, "tricky_traps.tex")
        for ext in ("lua", "json"):
            cfg_path = os.path.join(FIXTURES_DIR, f"tricky_traps.ltxuarc.{ext}")
            code, out, err = self._invoke(["check", "--format=json", f"--config={cfg_path}", target])
            self.assertEqual(code, 0, msg=f"Failed for .{ext}: {err}\n{out}")
            data = json.loads(out)
            self.assertEqual(data["summary"]["total"], 0, msg=f"Unexpected diags for .{ext}: {data['diagnostics']}")

    def test_fixture_broken_all_families_coverage_and_sarif_schema(self) -> None:
        target = os.path.join(FIXTURES_DIR, "broken_all_families.tex")
        code, out, err = self._invoke(["check", "--format=sarif", target])
        self.assertEqual(code, 1, msg=err)
        sarif = json.loads(out)
        self.assertEqual(sarif["$schema"], "https://json.schemastore.org/sarif-2.1.0.json")
        self.assertEqual(sarif["version"], "2.1.0")
        run0 = sarif["runs"][0]
        driver = run0["tool"]["driver"]
        self.assertEqual(driver["name"], "ltxua")
        self.assertEqual(len(driver["rules"]), 36)

        results = run0["results"]
        triggered_ids = {r["ruleId"] for r in results}
        triggered_families = {rid.split("-")[1] for rid in triggered_ids}
        self.assertEqual(triggered_families, {"META", "PKG", "FIG", "TAB", "STR", "TAG"})
        self.assertGreaterEqual(len(triggered_ids), 29)
        for res in results:
            self.assertIn(res["level"], ("error", "warning", "note"))
            loc = res["locations"][0]["physicalLocation"]
            self.assertNotIn("\\", loc["artifactLocation"]["uri"])
            self.assertGreaterEqual(loc["region"]["startLine"], 1)
            self.assertGreaterEqual(loc["region"]["startColumn"], 1)
            self.assertIn("fix", res["properties"])

    def test_fixture_post_compile_audit_json(self) -> None:
        base = os.path.join(FIXTURES_DIR, "post_compile")
        code, out, err = self._invoke(
            [
                "audit",
                "--format=json",
                f"--log={os.path.join(base, 'doc.log')}",
                f"--tags={os.path.join(base, 'doc_tags.xml')}",
                f"--verapdf={os.path.join(base, 'doc_verapdf.json')}",
                os.path.join(base, "doc.tex"),
            ]
        )
        self.assertEqual(code, 1, msg=err)
        data = json.loads(out)
        post_ids = {d["rule_id"] for d in data["diagnostics"] if d["source"] == "post"}
        self.assertEqual(post_ids, {"UA-POST-001", "UA-POST-002", "UA-POST-003", "UA-POST-004", "UA-POST-005"})
        confs = {d["confidence"] for d in data["diagnostics"] if d["source"] == "post"}
        self.assertEqual(confs, {"exact", "approximate"})

    def test_human_and_porcelain_formats(self) -> None:
        target = os.path.join(FIXTURES_DIR, "broken_all_families.tex")
        code_h, out_h, _ = self._invoke(["check", "--format=human", target])
        code_p, out_p, _ = self._invoke(["check", "--porcelain", target])
        self.assertEqual(code_h, 1)
        self.assertEqual(code_p, 1)
        self.assertIn("Summary:", out_h)
        self.assertIn("[UA-FIG-001]", out_h)
        lines = [ln for ln in out_p.splitlines() if ln.strip()]
        self.assertGreater(len(lines), 25)
        for ln in lines:
            self.assertGreaterEqual(len(ln.split(":")), 7)

    def test_cli_help_version_strict_and_errors(self) -> None:
        self.assertEqual(self._invoke(["--help"])[0], 0)
        code_v, out_v, _ = self._invoke(["--version"])
        self.assertEqual(code_v, 0)
        self.assertIn("0.1.0", out_v)
        self.assertEqual(self._invoke(["check", "nonexistent_file_xyz.tex"])[0], 2)
        self.assertEqual(self._invoke(["check", "--format=xml", "x.tex"])[0], 2)
        self.assertEqual(self._invoke(["audit", os.path.join(FIXTURES_DIR, "clean_ua2", "main.tex")])[0], 2)

        # --strict turns warning-only docs into exit code 1
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "warn.tex")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(_base_doc(body="\\href{https://example.org}{click here}\n"))
            self.assertEqual(self._invoke(["check", p])[0], 0)
            self.assertEqual(self._invoke(["check", "--strict", p])[0], 1)


if __name__ == "__main__":
    unittest.main()
