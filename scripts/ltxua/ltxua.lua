#!/usr/bin/env texlua
-- ltxua.lua — Pure-texlua CLI entrypoint for ltxua v0.1.0
-- Copyright (c) 2026 Matan1986
-- License: MIT (planned dual MIT / LPPL 1.3c+ for CTAN release)
-- Pure-Lua 5.3 (texlua) implementation; zero external runtime dependencies

-- Initialize kpse when executed under texlua (pass arg[-1] as argv0 per TeX Live convention)
if kpse and type(kpse.set_program_name) == "function" then
  pcall(kpse.set_program_name, (arg and arg[-1]) or "texlua", "ltxua")
end

-- Bootstrap module loader: check script_dir first (standalone repo), then fall back to kpse/package.path
local script_path = (arg and arg[0]) or "scripts/ltxua/ltxua.lua"
local script_dir = script_path:gsub("\\", "/"):match("^(.*)/[^/]+$") or "."
package.path = script_dir .. "/?.lua;" .. package.path
if type(package.searchers) == "table" then
  table.insert(package.searchers, 2, function(modname)
    local candidate = script_dir .. "/" .. modname:gsub("%.", "/") .. ".lua"
    local loader = loadfile(candidate)
    if loader then
      return loader, candidate
    end
    return "\n\tno file '" .. candidate .. "'"
  end)
end

local cfgmod = require("ltxua-config")
local project_mod = require("ltxua-project")
local statusdb_mod = require("ltxua-statusdb")
local rules_static = require("ltxua-rules-static")
local post_mod = require("ltxua-post")
local report_mod = require("ltxua-report")

local USAGE = [[
ltxua v0.1.0 — Pure-texlua LaTeX PDF/UA-2 & Tagging Preflight Linter

Usage:
  texlua ltxua.lua check [options] <root.tex>
  texlua ltxua.lua audit [options] <root.tex> --log <file.log> [--tags <tags.xml>] [--verapdf <report.json>]

Options:
  --format=human|porcelain|json|sarif   Output format (default: human)
  --porcelain | --json | --sarif        Shorthand format flags
  --config=<path>                       Path to .ltxuarc.lua configuration file
  --statusdb=<path>                     Override latex-tagging-status TSV/YAML path
  --log=<path>                          Post-compile .log file (audit mode)
  --tags=<path>                         show-pdf-tags --xml dump (audit mode)
  --verapdf=<path>                      veraPDF --format json report (audit mode)
  --strict                              Treat warnings as exit code 1
  -V, --version                         Print version
  -h, --help                            Show this help

Exit codes:
  0  No error diagnostics (or no warnings under --strict)
  1  One or more error diagnostics reported
  2  CLI usage, I/O, or configuration error
]]

local function merged_catalog()
  local all = {}
  for k, v in pairs(rules_static.RULE_CATALOG) do
    all[k] = v
  end
  for k, v in pairs(post_mod.RULE_CATALOG) do
    all[k] = v
  end
  return all
end

local function main(argv)
  local opts, parse_err = cfgmod.parse_cli(argv)
  if parse_err then
    io.stderr:write("ltxua error: " .. parse_err .. "\n")
    return 2
  end

  if opts.help then
    io.stdout:write(USAGE)
    return 0
  end
  if opts.version then
    io.stdout:write("ltxua " .. cfgmod.VERSION .. "\n")
    return 0
  end

  if not opts.command or not opts.target then
    io.stderr:write("ltxua error: expected subcommand ('check' or 'audit') and <root.tex>.\n")
    io.stderr:write(USAGE)
    return 2
  end

  -- Load config (explicit or auto-discovered .ltxuarc.lua)
  local cfg_path = opts.config or cfgmod.discover_config(opts.target)
  local config, cfg_err = cfgmod.load_config(cfg_path)
  if cfg_err then
    io.stderr:write("ltxua config error: " .. cfg_err .. "\n")
    return 2
  end
  if opts.strict then
    config.strict = true
  end

  -- Load status DB
  local statusdb, db_err
  if opts.statusdb then
    statusdb, db_err = statusdb_mod.load_file(opts.statusdb)
    if db_err then
      io.stderr:write("ltxua statusdb error: " .. db_err .. "\n")
      return 2
    end
  else
    statusdb = statusdb_mod.discover_default(script_dir)
  end

  -- Load multi-file LaTeX project
  local project, proj_err = project_mod.load_project(opts.target, config)
  if proj_err then
    io.stderr:write("ltxua project error: " .. proj_err .. "\n")
    return 2
  end

  -- Run Mode 1 static rules
  local diags = rules_static.run(project, statusdb, config)

  -- Run Mode 2 post-compile correlator if audit mode
  if opts.command == "audit" then
    if not opts.log and not opts.tags and not opts.verapdf then
      io.stderr:write("ltxua error: 'audit' requires at least one of --log, --tags, or --verapdf.\n")
      return 2
    end
    local post_diags, post_err = post_mod.run(project, opts, config)
    if post_err then
      io.stderr:write("ltxua audit error: " .. post_err .. "\n")
      return 2
    end
    for _, pd in ipairs(post_diags) do
      diags[#diags + 1] = pd
    end
  end

  -- Stable deterministic sort by (file, line, col, rule_id)
  table.sort(diags, function(a, b)
    if a.file ~= b.file then return a.file < b.file end
    if a.line ~= b.line then return a.line < b.line end
    if a.col ~= b.col then return a.col < b.col end
    return a.rule_id < b.rule_id
  end)

  local meta = {
    version = cfgmod.VERSION,
    mode = opts.command,
    root = project.root,
  }
  io.stdout:write(report_mod.render(opts.format, diags, meta, merged_catalog()))

  local summary = report_mod.summarize(diags)
  if summary.errors > 0 then
    return 1
  end
  if config.strict and summary.warnings > 0 then
    return 1
  end
  return 0
end

local exit_code = main(arg or {})
os.exit(exit_code)
