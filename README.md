# `ltxua` (v0.1.0)

[![CI](https://github.com/Matan1986/ltxua/actions/workflows/ci.yml/badge.svg)](https://github.com/Matan1986/ltxua/actions/workflows/ci.yml)

**Pure-`texlua` LaTeX PDF/UA-2 & Tagging Preflight Linter and Post-Compile Diagnostic Correlator**

- **Author:** Matan1986 (`https://github.com/Matan1986/ltxua`)
- **License:** MIT License (provided strictly AS-IS, without warranty or liability; see [`LICENSE`](LICENSE)); planned dual **MIT / LPPL 1.3c+** licensing for CTAN / TeX Live release
- **Runtime:** Pure Lua 5.3 targeting TeX Live's bundled `texlua` (zero JVM, zero Python/Node required at runtime), accompanied by a pure-Python 3.12 stdlib behavioral reference & test suite

---

## 1. Overview & Motivation

Migrating LaTeX documents, thesis classes, textbooks, and CI workflows to native LaTeX Tagged PDF (`\DocumentMetadata{tagging=on, pdfstandard=ua-2, pdfversion=2.0}`) often involves a slow compile-and-guess cycle: authors wait for multi-pass LuaLaTeX compilation and heavy JVM-based `veraPDF` runs only to receive low-level ISO 14289-2 clause errors without `.tex` file/line attribution or LaTeX-native fixes.

`ltxua` closes this gap with two complementary execution modes:

1. **Mode 1 — Static Preflight (`ltxua check`):**
   - Fast, deterministic, zero-compilation static inspection across multi-file LaTeX projects (`\input`, `\include`, `\subfile`, `\import`).
   - Evaluates **31 static rules** across 6 families (`META`, `PKG`, `FIG`, `TAB`, `STR`, `TAG`) while skipping `verbatim`, `lstlisting`, `minted`, `comment`, and `\ExplSyntaxOn ... \ExplSyntaxOff` regions (leaving `expl3` package code linting to `explcheck`).
   - Integrates with TeX Live's `latex-tagging-status` compatibility registry via `kpse` (with an offline sample subset in `data/latex-tagging-status-sample.tsv` for standalone execution and deterministic CI).
2. **Mode 2 — Post-Compile Diagnostic Correlator (`ltxua audit`):**
   - Evaluates **5 post-compile rules** (`UA-POST-001` .. `UA-POST-005`) across:
     - LuaLaTeX `.log` files (`tagpdf`, `latex-lab`, `pdfmanagement`, `luamml`, missing Unicode / `ActualText` warnings) with TeX `(./file.tex ...)` include-stack line resolution.
     - `show-pdf-tags --xml` structure tree dumps (pure-Lua streaming XML parser — no Java required).
     - Optional `veraPDF --format json` reports (pure-Lua JSON parser mapping 25 LaTeX-relevant ISO 14289-2:2024 clauses to LaTeX-native remediation hints).
   - Correlates PDF structure findings back to `.tex` source files using content-first caption/heading matching (`confidence="exact"`) with deterministic sequential fallback (`confidence="approximate"`).

> **Scope Disclaimer:** `ltxua` is a developer preflight and correlation tool; it complements rather than replaces authoritative PDF/UA-2 validation tools such as `veraPDF`, and does not perform full Turing-complete TeX macro expansion in Mode 1.

---

## 2. Repository Layout

```text
ltxua/
├── LICENSE                                  # MIT License (AS-IS)
├── README.md                                # This document
├── build.lua                                # l3build CTAN / TDS packaging scaffold
├── .gitignore                               # Python, Lua, and TeX build ignores
├── .github/workflows/ci.yml                 # Dual CI: Python reference tests + live texlua TeX Live CI
├── data/
│   └── latex-tagging-status-sample.tsv      # Offline compatibility subset for standalone runs & tests
├── scripts/ltxua/                           # Pure-Lua 5.3 (texlua) implementation
│   ├── ltxua.lua                            # CLI entrypoint & exit-code orchestration (0/1/2)
│   ├── ltxua-config.lua                     # CLI flags, safe .ltxuarc.lua loader, % ltxua: pragmas
│   ├── ltxua-lexer.lua                      # Verbatim/minted/expl3-safe LaTeX tokenizer
│   ├── ltxua-project.lua                    # Cycle-safe multi-file graph (\input/\include/\subfile/\import)
│   ├── ltxua-statusdb.lua                   # Live kpse reader + TSV/YAML-subset status DB parser
│   ├── ltxua-rules-static.lua               # 31 static preflight rules (META/PKG/FIG/TAB/STR/TAG)
│   ├── ltxua-post.lua                       # Mode 2 correlator (.log, show-pdf-tags XML, veraPDF JSON)
│   └── ltxua-report.lua                     # human, porcelain, json, and SARIF 2.1.0 formatters
├── ref_python/ltxua_ref/                    # Pure-Python 3.12 stdlib behavioral reference mirror
├── tests/
│   ├── fixtures/                            # Real-world TeX edge-case & post-compile test fixtures
│   ├── test_ltxua.py                        # Executable pure-stdlib unit & integration suite
│   └── test_lua_sanity.py                   # Static Lua block/delimiter/require/36-rule parity auditor
└── examples/
    ├── sample_broken_sarif.json             # Generated SARIF 2.1.0 output from broken_all_families.tex
    └── sample_audit_report.json             # Generated Mode 2 JSON audit output from post_compile/doc.tex
```

---

## 3. Usage

### 3.1 Pure-`texlua` CLI

Requires TeX Live's bundled `texlua` (Lua 5.3 with built-in `kpse`, `lfs`, and optional `lpeg`):

```bash
# Mode 1: Static preflight
texlua scripts/ltxua/ltxua.lua check path/to/main.tex
texlua scripts/ltxua/ltxua.lua check --format=sarif path/to/main.tex > ltxua.sarif
texlua scripts/ltxua/ltxua.lua check --format=porcelain --config=.ltxuarc.lua path/to/main.tex

# Mode 2: Post-compile audit & source correlation
texlua scripts/ltxua/ltxua.lua audit path/to/main.tex \
  --log path/to/main.log \
  --tags path/to/main_tags.xml \
  --verapdf path/to/verapdf.json \
  --format=json
```

### 3.2 Pure-Python 3.12 Reference CLI (Zero External Dependencies)

For hosts without TeX Live installed, `ref_python/ltxua_ref/` provides an exact 36-rule behavioral mirror using Python 3.12 stdlib only:

```bash
# Mode 1: Static preflight
python -m ref_python.ltxua_ref check tests/fixtures/clean_ua2/main.tex
python -m ref_python.ltxua_ref check --format=sarif tests/fixtures/broken_all_families.tex

# Mode 2: Post-compile audit
python -m ref_python.ltxua_ref audit tests/fixtures/post_compile/doc.tex \
  --log tests/fixtures/post_compile/doc.log \
  --tags tests/fixtures/post_compile/doc_tags.xml \
  --verapdf tests/fixtures/post_compile/doc_verapdf.json \
  --format=json
```

### Exit Codes

| Exit Code | Meaning |
|---|---|
| `0` | Success — zero `error`-severity diagnostics (`warning`/`info` allowed unless `--strict` is passed) |
| `1` | Lint/audit failure — one or more `error` diagnostics (or `warning` under `--strict`) |
| `2` | CLI usage error, unreadable input file, or malformed config/artifact |

---

## 4. Configuration (`.ltxuarc.lua` / `.ltxuarc.json`) & Inline Pragmas

### `.ltxuarc.lua`

`ltxua-config.lua` loads `.ltxuarc.lua` inside a restricted empty Lua sandbox environment (no `os`, `io`, or global side effects):

```lua
return {
  custom_graphics = {
    myfig = { alt_arg = 2 },
  },
  custom_tables = { "mytabular" },
  disabled_rules = { "UA-STR-006" },
  severity_overrides = {
    ["UA-FIG-005"] = "warning",
  },
}
```

### Inline Source Pragmas

- `% ltxua: disable-next-line=UA-FIG-001` — suppresses listed comma-separated rule IDs (or `all`) on the next non-blank line.
- `% ltxua: disable=UA-STR-004` — if placed at the end of a code line, suppresses on that line; if placed on a standalone comment line, suppresses until `% ltxua: enable=UA-STR-004` (or `all`) or end of file.

---

## 5. Complete 36-Rule Catalog Summary

| Family | Rules | Count | Focus |
|---|---|---:|---|
| `META` | `UA-META-001` .. `UA-META-006` | 6 | `\DocumentMetadata` presence/ordering, `tagging=on`, BCP-47 `lang`, `pdfstandard=ua-2`/`pdfversion=2.0`/title, MathML-SE setup |
| `PKG` | `UA-PKG-001` .. `UA-PKG-005` | 5 | `latex-tagging-status` audit (`currently-incompatible`/`no-support`, `partially-compatible`, `unknown`), legacy accessibility packages, LuaLaTeX/MathML-SE engine hints |
| `FIG` | `UA-FIG-001` .. `UA-FIG-005` | 5 | `\includegraphics` & custom macro `alt`/`artifact`, empty `alt`, placeholder `alt`, TikZ/PGF/CircuiTikZ wrappers, missing `figure` caption |
| `TAB` | `UA-TAB-001` .. `UA-TAB-005` | 5 | Table header declarations, `header-rows=0` on captioned data tables, `\multicolumn`/`\multirow` scope notice, nested `tabular`, layout-grid `tabular` in `\author`/`titlepage` |
| `STR` | `UA-STR-001` .. `UA-STR-006` | 6 | Heading skips, empty headings, plain-TeX `$$...$$`, non-descriptive `\href`, visual pseudo-headings, color-only `\textcolor` emphasis |
| `TAG` | `UA-TAG-001` .. `UA-TAG-004` | 4 | Balanced `\tagstructbegin`/`\tagstructend`, balanced `\tagmcbegin`/`\tagmcend`, deprecated pre-v1.0 `tagpdf` keys, raw `\pdfcatalog`/`\special`/`\pdfliteral` |
| `POST` | `UA-POST-001` .. `UA-POST-005` | 5 | `.log` `tagpdf`/socket errors, `.log` `luamml`/Unicode warnings, `show-pdf-tags` XML `<Figure>`/`<Table>`/`<Formula>` defects, XML heading/`Lang`/`Title` defects, `veraPDF` JSON ISO 14289-2 mapping |

---

## 6. Testing & CI Verification

GitHub Actions (`.github/workflows/ci.yml`) runs two complementary zero-JVM jobs on every push and pull request:

1. **`python-reference-tests`:** Compiles all Python reference/test modules and runs `python -B -m unittest discover -s tests -v`, covering all 36 rules, fixtures, and static Lua 5.3 delimiter/block/require-graph/parity checks.
2. **`texlua-live-ci` (`texlive/texlive:latest`):** Executes `texlua scripts/ltxua/ltxua.lua` live against the fixture suite (`clean_ua2/main.tex`, `preamble_split/main.tex`, `tricky_traps.tex`, `broken_all_families.tex`, and `post_compile/doc.tex`), checking exit codes and validating emitted JSON and SARIF 2.1.0 outputs with Python stdlib `json`.

Run the pure-stdlib test suite locally:

```bash
python -B -m unittest discover -s tests -v
```

---

## 7. License & Maintenance

Copyright (c) 2026 Matan1986. Released under the MIT License (see [`LICENSE`](LICENSE)) strictly AS-IS, without warranty or liability. Planned CTAN/TeX Live releases will be dual-licensed under MIT and LPPL 1.3c+.
