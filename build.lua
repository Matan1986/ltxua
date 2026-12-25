-- build.lua — l3build CTAN / TeX Live packaging scaffold for ltxua
-- Copyright (c) 2026 Matan1986
-- License: MIT (planned dual MIT / LPPL 1.3c+ for CTAN release)

module = "ltxua"

-- TDS layout: pure texlua scripts installed under scripts/ltxua/
sourcefiles  = { "scripts/ltxua/*.lua", "data/latex-tagging-status-sample.tsv" }
installfiles = { "scripts/ltxua/*.lua", "data/latex-tagging-status-sample.tsv" }
scriptfiles  = { "scripts/ltxua/ltxua.lua" }
scriptmanfiles = {}

textfiles = { "README.md", "LICENSE" }
docfiles  = { "README.md", "examples/*.json" }

-- Custom TDS location mapping for script modules and sample data
tdslocations = {
  "scripts/ltxua/ltxua.lua",
  "scripts/ltxua/ltxua-config.lua",
  "scripts/ltxua/ltxua-lexer.lua",
  "scripts/ltxua/ltxua-project.lua",
  "scripts/ltxua/ltxua-statusdb.lua",
  "scripts/ltxua/ltxua-rules-static.lua",
  "scripts/ltxua/ltxua-post.lua",
  "scripts/ltxua/ltxua-report.lua",
  "scripts/ltxua/data/latex-tagging-status-sample.tsv",
}

-- CTAN metadata (staged for v1.0.0 submission)
uploadconfig = {
  pkg        = "ltxua",
  version    = "0.1.0",
  author     = "Matan1986",
  uploader   = "Matan1986",
  email      = "257523551+Matan1986@users.noreply.github.com",
  license    = "mit",
  summary    = "Pure-texlua LaTeX PDF/UA-2 and tagging preflight linter and post-compile correlator",
  topic      = { "accessibility", "pdf-ua", "linting", "lua" },
  ctanPath   = "/support/ltxua",
  repository = "https://github.com/Matan1986/ltxua",
  announcement = "Initial v0.1.0 pure-texlua prototype release.",
}

-- No .dtx unpacking required for pure Lua scripts
unpackfiles = {}
typesetfiles = {}
checkengines = { "luatex" }
stdengine = "luatex"
