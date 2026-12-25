"""cli.py — Executable pure-Python stdlib CLI for ltxua_ref."""

from __future__ import annotations

import sys
from typing import TextIO

from . import VERSION
from . import config as cfgmod
from . import post as post_mod
from . import project as project_mod
from . import report as report_mod
from . import rules_static
from . import statusdb as statusdb_mod

USAGE = """ltxua v0.1.0 (Python 3.12 stdlib behavioral reference CLI)

Usage:
  python -m ref_python.ltxua_ref check [options] <root.tex>
  python -m ref_python.ltxua_ref audit [options] <root.tex> --log <file.log> [--tags <tags.xml>] [--verapdf <report.json>]

Options:
  --format=human|porcelain|json|sarif   Output format (default: human)
  --porcelain | --json | --sarif        Shorthand format flags
  --config=<path>                       Path to .ltxuarc.lua or .ltxuarc.json
  --statusdb=<path>                     Override latex-tagging-status TSV/YAML path
  --log=<path>                          Post-compile .log file (audit mode)
  --tags=<path>                         show-pdf-tags --xml dump (audit mode)
  --verapdf=<path>                      veraPDF --format json report (audit mode)
  --strict                              Treat warnings as exit code 1
  -V, --version                         Print version
  -h, --help                            Show this help
"""


def merged_catalog() -> dict[str, dict[str, str]]:
    catalog = dict(rules_static.RULE_CATALOG)
    catalog.update(post_mod.RULE_CATALOG)
    return catalog


def run_cli(argv: list[str], stdout: TextIO | None = None, stderr: TextIO | None = None) -> int:
    out = stdout or sys.stdout
    err = stderr or sys.stderr

    opts, parse_err = cfgmod.parse_cli(argv)
    if parse_err or opts is None:
        err.write(f"ltxua error: {parse_err}\n")
        return 2

    if opts.help:
        out.write(USAGE)
        return 0
    if opts.version:
        out.write(f"ltxua {VERSION}\n")
        return 0

    if not opts.command or not opts.target:
        err.write("ltxua error: expected subcommand ('check' or 'audit') and <root.tex>.\n")
        err.write(USAGE)
        return 2

    cfg_path = opts.config or cfgmod.discover_config(opts.target)
    config, cfg_err = cfgmod.load_config(cfg_path)
    if cfg_err or config is None:
        err.write(f"ltxua config error: {cfg_err}\n")
        return 2
    if opts.strict:
        config.strict = True

    if opts.statusdb:
        statusdb, db_err = statusdb_mod.load_file(opts.statusdb)
        if db_err:
            err.write(f"ltxua statusdb error: {db_err}\n")
            return 2
    else:
        statusdb = statusdb_mod.discover_default()

    project, proj_err = project_mod.load_project(opts.target, config)
    if proj_err or project is None:
        err.write(f"ltxua project error: {proj_err}\n")
        return 2

    diags = rules_static.run(project, statusdb, config)

    if opts.command == "audit":
        if not opts.log and not opts.tags and not opts.verapdf:
            err.write("ltxua error: 'audit' requires at least one of --log, --tags, or --verapdf.\n")
            return 2
        post_diags, post_err = post_mod.run(project, opts, config)
        if post_err or post_diags is None:
            err.write(f"ltxua audit error: {post_err}\n")
            return 2
        diags.extend(post_diags)

    diags.sort(key=lambda d: (d["file"], d["line"], d["col"], d["rule_id"]))

    meta = {"version": VERSION, "mode": opts.command, "root": project.root}
    out.write(report_mod.render(opts.format, diags, meta, merged_catalog()))

    summary = report_mod.summarize(diags)
    if summary["errors"] > 0:
        return 1
    if config.strict and summary["warnings"] > 0:
        return 1
    return 0
