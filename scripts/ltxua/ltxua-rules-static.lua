-- ltxua-rules-static.lua — 31 static preflight rules (META, PKG, FIG, TAB, STR, TAG)
-- Copyright (c) 2026 Matan1986
-- License: MIT

local lexer = require("ltxua-lexer")
local cfgmod = require("ltxua-config")

local M = {}

M.RULE_CATALOG = {
  ["UA-META-001"] = {
    id = "UA-META-001", family = "META", severity = "error",
    title = "Missing \\DocumentMetadata",
    reference = "ISO 14289-2 §8.2 / LaTeX Tagging Project",
    hint = "Add \\DocumentMetadata{lang=en, pdfversion=2.0, pdfstandard=ua-2, tagging=on} before \\documentclass.",
  },
  ["UA-META-002"] = {
    id = "UA-META-002", family = "META", severity = "error",
    title = "\\DocumentMetadata placed after \\documentclass",
    reference = "LaTeX PDF Management / pdfmanagement",
    hint = "Move \\DocumentMetadata{...} so that it appears strictly before \\documentclass.",
  },
  ["UA-META-003"] = {
    id = "UA-META-003", family = "META", severity = "error",
    title = "Tagging not enabled in \\DocumentMetadata",
    reference = "ISO 14289-2 §8.2",
    hint = "Add tagging=on inside \\DocumentMetadata{...}.",
  },
  ["UA-META-004"] = {
    id = "UA-META-004", family = "META", severity = "error",
    title = "Missing or invalid BCP-47 language tag",
    reference = "ISO 14289-2 §8.2.5.14 / BCP-47",
    hint = "Specify a valid BCP-47 language tag in \\DocumentMetadata{...}, e.g., lang=en or lang=en-US.",
  },
  ["UA-META-005"] = {
    id = "UA-META-005", family = "META", severity = "warning",
    title = "Incomplete PDF/UA-2 standard, version, or title metadata",
    reference = "ISO 14289-2 §8.2.1 / §8.8",
    hint = "Set pdfstandard=ua-2, pdfversion=2.0 in \\DocumentMetadata and define \\title{...} or \\hypersetup{pdftitle={...}}.",
  },
  ["UA-META-006"] = {
    id = "UA-META-006", family = "META", severity = "warning",
    title = "Math content present without MathML-SE or explicit math tagging setup",
    reference = "ISO 14289-2 §8.2.5.20 / LaTeX luamml",
    hint = "Add tagging-setup={math/setup=mathml-SE} inside \\DocumentMetadata{...} (requires LuaLaTeX).",
  },
  ["UA-PKG-001"] = {
    id = "UA-PKG-001", family = "PKG", severity = "error",
    title = "Class or package is incompatible with LaTeX tagging",
    reference = "LaTeX Tagging Project latex-tagging-status",
    hint = "Replace or remove the incompatible package/class with a tagging-compatible alternative.",
  },
  ["UA-PKG-002"] = {
    id = "UA-PKG-002", family = "PKG", severity = "warning",
    title = "Class or package is only partially compatible with tagging",
    reference = "LaTeX Tagging Project latex-tagging-status",
    hint = "Review the latex-tagging-status note and verify the compiled PDF structure tree with 'ltxua audit --tags'.",
  },
  ["UA-PKG-003"] = {
    id = "UA-PKG-003", family = "PKG", severity = "info",
    title = "Class or package has unknown tagging compatibility",
    reference = "LaTeX Tagging Project latex-tagging-status",
    hint = "Test the compiled PDF with 'ltxua audit --tags' and check upstream latex-tagging-status.",
  },
  ["UA-PKG-004"] = {
    id = "UA-PKG-004", family = "PKG", severity = "error",
    title = "Deprecated or legacy accessibility package loaded",
    reference = "LaTeX Tagging Project / tagpdf migration",
    hint = "Remove legacy accessibility packages and use native \\DocumentMetadata{tagging=on, pdfstandard=ua-2}.",
  },
  ["UA-PKG-005"] = {
    id = "UA-PKG-005", family = "PKG", severity = "warning",
    title = "Non-LuaLaTeX engine or pdfTeX-only package used with MathML-SE / PDF/UA-2",
    reference = "LaTeX luamml / LuaLaTeX requirement",
    hint = "Compile with lualatex and remove pdfTeX/XeTeX-only encoding packages (e.g., inputenc, cmap).",
  },
  ["UA-FIG-001"] = {
    id = "UA-FIG-001", family = "FIG", severity = "error",
    title = "Graphic missing alt text or artifact declaration",
    reference = "ISO 14289-2 §8.2.5.26",
    hint = "Add alt={concise description} or artifact to \\includegraphics[...]{...}.",
  },
  ["UA-FIG-002"] = {
    id = "UA-FIG-002", family = "FIG", severity = "error",
    title = "Graphic has empty or whitespace-only alt text",
    reference = "ISO 14289-2 §8.2.5.26",
    hint = "Provide meaningful alternative text inside alt={...}, or mark decorative graphics with artifact.",
  },
  ["UA-FIG-003"] = {
    id = "UA-FIG-003", family = "FIG", severity = "warning",
    title = "Graphic uses placeholder or filename-like alt text",
    reference = "ISO 14289-2 §8.2.5.26 / WCAG 1.1.1",
    hint = "Replace placeholder alt text with a concise description of the information conveyed by the graphic.",
  },
  ["UA-FIG-004"] = {
    id = "UA-FIG-004", family = "FIG", severity = "warning",
    title = "Vector drawing environment lacks alt text or artifact tagging wrapper",
    reference = "ISO 14289-2 §8.2.5.26",
    hint = "Wrap tikzpicture/pgfpicture/circuitikz with \\tagstructbegin{tag=Figure, alt={...}} ... \\tagstructend or mark as artifact.",
  },
  ["UA-FIG-005"] = {
    id = "UA-FIG-005", family = "FIG", severity = "info",
    title = "Non-artifact figure environment lacks \\caption",
    reference = "ISO 14289-2 §8.2.5.26 / Document Usability",
    hint = "Add a descriptive \\caption{...} inside the figure environment (or mark decorative images as artifact).",
  },
  ["UA-TAB-001"] = {
    id = "UA-TAB-001", family = "TAB", severity = "warning",
    title = "Table environment lacks table header or presentation tagging declaration",
    reference = "ISO 14289-2 §8.2.5.26 / LaTeX table socket",
    hint = "Add \\tagpdfsetup{table/header-rows={1}} (or table/tagging=presentation for layout tables).",
  },
  ["UA-TAB-002"] = {
    id = "UA-TAB-002", family = "TAB", severity = "warning",
    title = "Captioned data table sets table/header-rows=0 without header columns",
    reference = "ISO 14289-2 §8.2.5.26",
    hint = "Set table/header-rows={1} or table/header-columns={1} for captioned data tables.",
  },
  ["UA-TAB-003"] = {
    id = "UA-TAB-003", family = "TAB", severity = "info",
    title = "Table uses \\multicolumn or \\multirow requiring header-scope audit",
    reference = "ISO 14289-2 §8.2.5.26",
    hint = "Inspect compiled table cell headers and scopes using 'ltxua audit --tags'.",
  },
  ["UA-TAB-004"] = {
    id = "UA-TAB-004", family = "TAB", severity = "warning",
    title = "Nested tabular environment breaks simple table tagging",
    reference = "ISO 14289-2 §8.2.5.26",
    hint = "Flatten nested tabular structures or mark outer layout grids with table/tagging=presentation.",
  },
  ["UA-TAB-005"] = {
    id = "UA-TAB-005", family = "TAB", severity = "info",
    title = "Layout tabular inside \\author, \\title, or titlepage lacks presentation tagging",
    reference = "ISO 14289-2 §8.2.5.26",
    hint = "Add \\tagpdfsetup{table/tagging=presentation} before layout-only tabular grids.",
  },
  ["UA-STR-001"] = {
    id = "UA-STR-001", family = "STR", severity = "error",
    title = "Skipped section heading hierarchy level",
    reference = "ISO 14289-2 §8.2.5.12",
    hint = "Avoid skipping heading levels; insert intermediate sectioning commands.",
  },
  ["UA-STR-002"] = {
    id = "UA-STR-002", family = "STR", severity = "error",
    title = "Empty section heading",
    reference = "ISO 14289-2 §8.2.5.12",
    hint = "Provide a descriptive non-empty title inside the sectioning command.",
  },
  ["UA-STR-003"] = {
    id = "UA-STR-003", family = "STR", severity = "error",
    title = "Plain-TeX $$...$$ display math bypasses LaTeX math tagging",
    reference = "ISO 14289-2 §8.2.5.20 / LaTeX luamml",
    hint = "Replace $$...$$ with \\[...\\] or an equation/align environment.",
  },
  ["UA-STR-004"] = {
    id = "UA-STR-004", family = "STR", severity = "warning",
    title = "Non-descriptive or bare-URL \\href link text",
    reference = "ISO 14289-2 §8.2.5.26 / WCAG 2.4.4",
    hint = "Use descriptive link text in \\href{url}{text} that explains the link destination.",
  },
  ["UA-STR-005"] = {
    id = "UA-STR-005", family = "STR", severity = "info",
    title = "Standalone visual pseudo-heading without sectioning command",
    reference = "ISO 14289-2 §8.2.5.12",
    hint = "Replace manual bold/size pseudo-headings with semantic \\section or \\subsection commands.",
  },
  ["UA-STR-006"] = {
    id = "UA-STR-006", family = "STR", severity = "info",
    title = "Color-only emphasis (\\textcolor) without semantic wrapper",
    reference = "WCAG 1.4.1 (Use of Color)",
    hint = "Pair \\textcolor with semantic emphasis (\\emph, \\textbf) or textual structure.",
  },
  ["UA-TAG-001"] = {
    id = "UA-TAG-001", family = "TAG", severity = "error",
    title = "Unbalanced \\tagstructbegin / \\tagstructend",
    reference = "LaTeX tagpdf",
    hint = "Match every \\tagstructbegin{...} with a corresponding \\tagstructend in the same scope.",
  },
  ["UA-TAG-002"] = {
    id = "UA-TAG-002", family = "TAG", severity = "error",
    title = "Unbalanced \\tagmcbegin / \\tagmcend",
    reference = "LaTeX tagpdf",
    hint = "Match every \\tagmcbegin{...} with a corresponding \\tagmcend.",
  },
  ["UA-TAG-003"] = {
    id = "UA-TAG-003", family = "TAG", severity = "warning",
    title = "Deprecated pre-v1.0 tagpdf key or command",
    reference = "LaTeX tagpdf v1.0+ migration",
    hint = "Replace deprecated pre-v1.0 tagpdf keys/commands with modern \\DocumentMetadata / tagpdf v1.0+ interfaces.",
  },
  ["UA-TAG-004"] = {
    id = "UA-TAG-004", family = "TAG", severity = "warning",
    title = "Raw low-level PDF injection command may emit untagged content",
    reference = "ISO 14289-2 §8.2 / PDF Content Streams",
    hint = "Replace \\pdfcatalog, \\special, or \\pdfliteral with LaTeX pdfmanagement / tagpdf interfaces.",
  },
}

local LEGACY_ACCESSIBILITY_PKGS = {
  accessibility = true,
  accsupp = true,
  axessibility = true,
}

local PDFTEX_ONLY_PKGS = {
  inputenc = true,
  cmap = true,
  xeCJK = true,
}

local PLACEHOLDER_ALTS = {
  image = true,
  figure = true,
  fig = true,
  picture = true,
  photo = true,
  graphic = true,
  diagram = true,
  plot = true,
  chart = true,
  todo = true,
  tbd = true,
  placeholder = true,
  ["alt text"] = true,
  ["insert alt"] = true,
  ["insert alt text"] = true,
  xxx = true,
  ["n/a"] = true,
}

local DRAWING_ENVS = {
  tikzpicture = true,
  pgfpicture = true,
  circuitikz = true,
}

local BASE_TABLE_ENVS = {
  tabular = true,
  ["tabular*"] = true,
  tabularx = true,
  longtable = true,
  tabulary = true,
}

local HEADING_LEVELS = {
  part = 0, ["part*"] = 0,
  chapter = 1, ["chapter*"] = 1,
  section = 2, ["section*"] = 2,
  subsection = 3, ["subsection*"] = 3,
  subsubsection = 4, ["subsubsection*"] = 4,
  paragraph = 5, ["paragraph*"] = 5,
  subparagraph = 6, ["subparagraph*"] = 6,
}

local GENERIC_LINK_TEXT = {
  ["click here"] = true,
  ["here"] = true,
  ["link"] = true,
  ["this link"] = true,
  ["more"] = true,
  ["read more"] = true,
  ["website"] = true,
  ["url"] = true,
  ["page"] = true,
  ["details"] = true,
}

local DEPRECATED_TAGPDF_KEYS = {
  uncompress = true,
  ["activate-all"] = true,
  interwordspace = true,
  newattribute = true,
  paratagging = true,
  ["add-new-tag"] = true,
  tabsorder = true,
}

local DEPRECATED_TAGPDF_CMDS = {
  tagpdfparaOn = true,
  tagpdfparaOff = true,
}

local RAW_PDF_CMDS = {
  pdfcatalog = true,
  special = true,
  pdfliteral = true,
}

local function trim(s)
  if type(s) ~= "string" then
    return ""
  end
  return (s:gsub("^%s+", ""):gsub("%s+$", ""))
end

local function is_valid_bcp47(lang)
  if type(lang) ~= "string" then
    return false
  end
  local t = trim(lang)
  if t == "" then
    return false
  end
  local parts = {}
  for part in (t .. "-"):gmatch("([^-]*)-") do
    parts[#parts + 1] = part
  end
  if #parts == 0 then
    return false
  end
  local primary = parts[1]
  if not primary:match("^[A-Za-z]+$") or #primary < 2 or #primary > 3 then
    return false
  end
  for i = 2, #parts do
    local sub = parts[i]
    if not sub:match("^[A-Za-z0-9]+$") or #sub < 1 or #sub > 8 then
      return false
    end
  end
  return true
end

local function basename_no_ext(path)
  if type(path) ~= "string" then
    return ""
  end
  local base = path:gsub("\\", "/"):match("([^/]+)$") or path
  local stem = base:gsub("%.[A-Za-z0-9]+$", "")
  return base:lower(), stem:lower()
end

local function is_placeholder_alt(alt, img_path)
  local norm = trim(alt):lower():gsub("[%s_%-]+", " ")
  if PLACEHOLDER_ALTS[norm] then
    return true
  end
  if norm:match("^todo[:%s%-]") or norm:match("^tbd[:%s%-]") then
    return true
  end
  if norm:match("^fig[%s_%-]?%d+$") or norm:match("^figure[%s_%-]?%d+$")
     or norm:match("^image[%s_%-]?%d+$") or norm:match("^img[%s_%-]?%d+$") then
    return true
  end
  if norm:match("%.[pPjJgGsStTeE][nNpPiIvViIpP][gGfFgGfFsS]?$")
     or norm:match("%.png$") or norm:match("%.jpe?g$")
     or norm:match("%.pdf$") or norm:match("%.eps$") or norm:match("%.svg$") then
    return true
  end
  if img_path and img_path ~= "" then
    local base, stem = basename_no_ext(img_path)
    if norm == base or (stem ~= "" and norm == stem) then
      return true
    end
  end
  return false
end

local function is_table_env(name, config)
  if BASE_TABLE_ENVS[name] then
    return true
  end
  if config and config.custom_tables and config.custom_tables[name] then
    return true
  end
  return false
end

local function emit(diags, project, config, rule_id, file, line, col, message, custom_hint)
  local meta = M.RULE_CATALOG[rule_id]
  if not meta then
    return
  end
  local doc = project.docs_by_file[file]
  local pragmas = doc and doc.pragmas or nil
  if cfgmod.is_suppressed(rule_id, line, pragmas, config) then
    return
  end
  diags[#diags + 1] = {
    rule_id = rule_id,
    family = meta.family,
    severity = cfgmod.effective_severity(rule_id, meta.severity, config),
    file = file,
    line = line or 1,
    col = col or 1,
    message = message,
    reference = meta.reference,
    hint = custom_hint or meta.hint,
    confidence = "exact",
    source = "static",
  }
end

function M.run(project, statusdb, config)
  local diags = {}
  local statusdb_mod = require("ltxua-statusdb")

  -- 1. META family (UA-META-001 .. UA-META-006)
  local dm_cmd, dm_idx = nil, nil
  local dc_cmd, dc_idx = nil, nil
  local has_title = false
  local math_setup_configured = false
  local mathml_requested = false
  local dm_kv = {}

  for idx, cmd in ipairs(project.commands) do
    if cmd.name == "DocumentMetadata" and not dm_cmd then
      dm_cmd = cmd
      dm_idx = idx
      dm_kv = lexer.parse_keyval(cmd.args[1] or "")
      local ts = dm_kv["tagging-setup"]
      if type(ts) == "string" then
        local tskv = lexer.parse_keyval(ts)
        if tskv["math/setup"] then
          math_setup_configured = true
          if tostring(tskv["math/setup"]):lower():find("mathml", 1, true) then
            mathml_requested = true
          end
        end
      end
      if type(dm_kv["testphase"]) == "string" and dm_kv["testphase"]:lower():find("math", 1, true) then
        math_setup_configured = true
      end
      if type(dm_kv["pdfstandard"]) == "string" and dm_kv["pdfstandard"]:lower():find("ua-2", 1, true) then
        mathml_requested = true
      end
    elseif cmd.name == "documentclass" and not dc_cmd then
      dc_cmd = cmd
      dc_idx = idx
    elseif cmd.name == "title" then
      if trim(cmd.args[1] or "") ~= "" then
        has_title = true
      end
    elseif cmd.name == "hypersetup" then
      local hkv = lexer.parse_keyval(cmd.args[1] or "")
      if type(hkv["pdftitle"]) == "string" and trim(hkv["pdftitle"]) ~= "" then
        has_title = true
      end
    elseif cmd.name == "tagpdfsetup" then
      local tkv = lexer.parse_keyval(cmd.args[1] or "")
      if tkv["math/setup"] then
        math_setup_configured = true
        if tostring(tkv["math/setup"]):lower():find("mathml", 1, true) then
          mathml_requested = true
        end
      end
    end
  end

  if not dm_cmd then
    local target_file = dc_cmd and dc_cmd.file or project.root
    local target_line = dc_cmd and dc_cmd.line or 1
    local target_col = dc_cmd and dc_cmd.col or 1
    emit(diags, project, config, "UA-META-001", target_file, target_line, target_col,
      "Document is missing \\DocumentMetadata{...} before \\documentclass.")
  else
    if dc_idx and dm_idx > dc_idx then
      emit(diags, project, config, "UA-META-002", dm_cmd.file, dm_cmd.line, dm_cmd.col,
        "\\DocumentMetadata appears after \\documentclass (must precede \\documentclass).")
    end

    local tagging_val = dm_kv["tagging"]
    local tagging_ok = (tagging_val == "on" or tagging_val == "true" or tagging_val == true)
    if not tagging_ok then
      emit(diags, project, config, "UA-META-003", dm_cmd.file, dm_cmd.line, dm_cmd.col,
        "\\DocumentMetadata does not enable tagging (expected tagging=on).")
    end

    local lang_val = dm_kv["lang"]
    if type(lang_val) ~= "string" or not is_valid_bcp47(lang_val) then
      emit(diags, project, config, "UA-META-004", dm_cmd.file, dm_cmd.line, dm_cmd.col,
        "\\DocumentMetadata is missing a valid BCP-47 lang=... attribute (got: " .. tostring(lang_val or "none") .. ").")
    end

    local missing_meta = {}
    local std_val = type(dm_kv["pdfstandard"]) == "string" and dm_kv["pdfstandard"]:lower() or ""
    if not std_val:find("ua-2", 1, true) then
      missing_meta[#missing_meta + 1] = "pdfstandard=ua-2"
    end
    local ver_val = type(dm_kv["pdfversion"]) == "string" and trim(dm_kv["pdfversion"]) or ""
    if ver_val ~= "2.0" then
      missing_meta[#missing_meta + 1] = "pdfversion=2.0"
    end
    if not has_title then
      missing_meta[#missing_meta + 1] = "document title (\\title or \\hypersetup{pdftitle=...})"
    end
    if #missing_meta > 0 then
      emit(diags, project, config, "UA-META-005", dm_cmd.file, dm_cmd.line, dm_cmd.col,
        "Missing PDF/UA-2 metadata: " .. table.concat(missing_meta, ", ") .. ".")
    end
  end

  if project.has_math and not math_setup_configured then
    local mf = dm_cmd and dm_cmd.file or (dc_cmd and dc_cmd.file or project.root)
    local ml = dm_cmd and dm_cmd.line or (dc_cmd and dc_cmd.line or 1)
    local mc = dm_cmd and dm_cmd.col or (dc_cmd and dc_cmd.col or 1)
    emit(diags, project, config, "UA-META-006", mf, ml, mc,
      "Math content detected without tagging-setup={math/setup=mathml-SE} (or explicit math/setup).")
  end

  -- 2. PKG family (UA-PKG-001 .. UA-PKG-005)
  local lualatex_recommended = mathml_requested or (dm_cmd ~= nil and project.has_math)
  if lualatex_recommended and (project.tex_program == "pdflatex" or project.tex_program == "xelatex") then
    emit(diags, project, config, "UA-PKG-005", project.root, 1, 1,
      "Magic comment selects '" .. project.tex_program .. "', but MathML-SE / PDF/UA-2 tagging requires LuaLaTeX.")
  end

  for _, cmd in ipairs(project.commands) do
    if cmd.name == "documentclass" or cmd.name == "usepackage" or cmd.name == "RequirePackage" then
      local raw_list = cmd.args[1] or ""
      local opt_raw = cmd.opt_args[1] or ""
      for item in raw_list:gmatch("[^,]+") do
        local pkg = trim(item)
        if pkg ~= "" then
          if LEGACY_ACCESSIBILITY_PKGS[pkg] then
            emit(diags, project, config, "UA-PKG-004", cmd.file, cmd.line, cmd.col,
              "Deprecated accessibility package '" .. pkg .. "' conflicts with native LaTeX tagging.",
              "Remove \\usepackage{" .. pkg .. "} and use \\DocumentMetadata{tagging=on, pdfstandard=ua-2}.")
          elseif pkg == "tagpdf" and not dm_cmd then
            emit(diags, project, config, "UA-PKG-004", cmd.file, cmd.line, cmd.col,
              "Direct \\usepackage{tagpdf} loaded without \\DocumentMetadata.",
              "Use \\DocumentMetadata{tagging=on, pdfstandard=ua-2} instead of loading tagpdf directly.")
          else
            if lualatex_recommended or dm_cmd ~= nil then
              if PDFTEX_ONLY_PKGS[pkg] then
                emit(diags, project, config, "UA-PKG-005", cmd.file, cmd.line, cmd.col,
                  "Package '" .. pkg .. "' indicates pdfTeX/XeTeX workflow incompatible with LuaLaTeX MathML-SE.")
              elseif pkg == "fontenc" and (opt_raw:find("T1", 1, true) or opt_raw:find("OT1", 1, true)) then
                emit(diags, project, config, "UA-PKG-005", cmd.file, cmd.line, cmd.col,
                  "Legacy fontenc [" .. opt_raw .. "] is unnecessary under LuaLaTeX; prefer fontspec/Unicode fonts.")
              end
            end

            if pkg ~= "tagpdf" then
              local entry = statusdb_mod.lookup(statusdb, pkg)
              if not entry or entry.status == "unknown" then
                emit(diags, project, config, "UA-PKG-003", cmd.file, cmd.line, cmd.col,
                  "Package/class '" .. pkg .. "' has unknown tagging compatibility in latex-tagging-status.")
              elseif entry.status == "currently-incompatible" or entry.status == "no-support" then
                local hint = (entry.note ~= "" and (entry.note .. " ") or "")
                  .. "Replace or remove '" .. pkg .. "'."
                emit(diags, project, config, "UA-PKG-001", cmd.file, cmd.line, cmd.col,
                  "Package/class '" .. pkg .. "' is rated '" .. entry.status .. "' in latex-tagging-status.", hint)
              elseif entry.status == "partially-compatible" then
                local hint = entry.note ~= "" and entry.note or M.RULE_CATALOG["UA-PKG-002"].hint
                emit(diags, project, config, "UA-PKG-002", cmd.file, cmd.line, cmd.col,
                  "Package/class '" .. pkg .. "' is rated 'partially-compatible' in latex-tagging-status.", hint)
              end
            end
          end
        end
      end
    end
  end

  -- Pre-index per-file tagpdf scopes, table setups, and graphics for FIG/TAB/TAG rules
  local preamble_table_setup = nil
  local table_setups_by_file = {}
  local captions_by_file = {}
  local tag_wraps_by_file = {}
  local non_artifact_graphics_by_file = {}

  for _, cmd in ipairs(project.commands) do
    local in_document = false
    for _, env in ipairs(cmd.env_stack) do
      if env.name == "document" then
        in_document = true
        break
      end
    end

    if cmd.name == "tagpdfsetup" then
      local tkv = lexer.parse_keyval(cmd.args[1] or "")
      local tinfo = {
        line = cmd.line,
        header_rows = tkv["table/header-rows"],
        header_cols = tkv["table/header-columns"],
        presentation = (tkv["table/tagging"] == "presentation"),
        has_alt = (tkv["alt"] ~= nil or tkv["artifact"] ~= nil),
      }
      if tinfo.header_rows ~= nil or tinfo.header_cols ~= nil or tinfo.presentation then
        if not in_document then
          preamble_table_setup = tinfo
        end
        table_setups_by_file[cmd.file] = table_setups_by_file[cmd.file] or {}
        local lst = table_setups_by_file[cmd.file]
        lst[#lst + 1] = tinfo
      end
      if tinfo.has_alt then
        tag_wraps_by_file[cmd.file] = tag_wraps_by_file[cmd.file] or {}
        local lst = tag_wraps_by_file[cmd.file]
        lst[#lst + 1] = cmd.line
      end
    elseif cmd.name == "caption" or cmd.name == "captionof" then
      captions_by_file[cmd.file] = captions_by_file[cmd.file] or {}
      local lst = captions_by_file[cmd.file]
      lst[#lst + 1] = cmd
    end
  end

  -- Also check \DocumentMetadata{tagging-setup={table/...}}
  if dm_kv["tagging-setup"] and type(dm_kv["tagging-setup"]) == "string" then
    local tskv = lexer.parse_keyval(dm_kv["tagging-setup"])
    if tskv["table/header-rows"] ~= nil or tskv["table/header-columns"] ~= nil
       or tskv["table/tagging"] == "presentation" then
      preamble_table_setup = {
        line = dm_cmd.line,
        header_rows = tskv["table/header-rows"],
        header_cols = tskv["table/header-columns"],
        presentation = (tskv["table/tagging"] == "presentation"),
      }
    end
  end

  -- Track per-file tagstruct / tagmc stacks for UA-TAG-001/002 and figure wrapper detection
  local struct_alt_ranges = {} -- file -> list of {start_line, end_line}

  for _, filepath in ipairs(project.files) do
    local doc = project.docs_by_file[filepath]
    local struct_stack = {}
    local mc_stack = {}
    struct_alt_ranges[filepath] = {}

    for _, cmd in ipairs(doc.commands) do
      if cmd.name == "tagstructbegin" then
        local kv = lexer.parse_keyval(cmd.args[1] or "")
        struct_stack[#struct_stack + 1] = {
          line = cmd.line,
          col = cmd.col,
          has_alt = (kv["alt"] ~= nil or kv["artifact"] ~= nil or kv["actualtext"] ~= nil),
        }
      elseif cmd.name == "tagstructend" then
        if #struct_stack == 0 then
          emit(diags, project, config, "UA-TAG-001", filepath, cmd.line, cmd.col,
            "Unmatched \\tagstructend without a preceding \\tagstructbegin.")
        else
          local top = struct_stack[#struct_stack]
          struct_stack[#struct_stack] = nil
          if top.has_alt then
            local r = struct_alt_ranges[filepath]
            r[#r + 1] = { start_line = top.line, end_line = cmd.line }
          end
        end
      elseif cmd.name == "tagmcbegin" then
        local kv = lexer.parse_keyval(cmd.args[1] or "")
        mc_stack[#mc_stack + 1] = {
          line = cmd.line,
          col = cmd.col,
          has_alt = (kv["artifact"] ~= nil or kv["alt"] ~= nil or kv["actualtext"] ~= nil),
        }
      elseif cmd.name == "tagmcend" then
        if #mc_stack == 0 then
          emit(diags, project, config, "UA-TAG-002", filepath, cmd.line, cmd.col,
            "Unmatched \\tagmcend without a preceding \\tagmcbegin.")
        else
          local top = mc_stack[#mc_stack]
          mc_stack[#mc_stack] = nil
          if top.has_alt then
            local r = struct_alt_ranges[filepath]
            r[#r + 1] = { start_line = top.line, end_line = cmd.line }
          end
        end
      elseif cmd.name == "tagpdfsetup" then
        local kv = lexer.parse_keyval(cmd.args[1] or "")
        for k in pairs(kv) do
          if DEPRECATED_TAGPDF_KEYS[k] then
            emit(diags, project, config, "UA-TAG-003", filepath, cmd.line, cmd.col,
              "Deprecated pre-v1.0 tagpdf key '" .. k .. "' inside \\tagpdfsetup.")
          end
        end
      elseif DEPRECATED_TAGPDF_CMDS[cmd.name] then
        emit(diags, project, config, "UA-TAG-003", filepath, cmd.line, cmd.col,
          "Deprecated pre-v1.0 tagpdf command '\\" .. cmd.name .. "'.")
      elseif RAW_PDF_CMDS[cmd.name] then
        emit(diags, project, config, "UA-TAG-004", filepath, cmd.line, cmd.col,
          "Raw PDF command '\\" .. cmd.name .. "' may inject untagged PDF operators or alter catalog.")
      end
    end

    for _, unclosed in ipairs(struct_stack) do
      emit(diags, project, config, "UA-TAG-001", filepath, unclosed.line, unclosed.col,
        "Unclosed \\tagstructbegin (missing matching \\tagstructend before end of file).")
    end
    for _, unclosed in ipairs(mc_stack) do
      emit(diags, project, config, "UA-TAG-002", filepath, unclosed.line, unclosed.col,
        "Unclosed \\tagmcbegin (missing matching \\tagmcend before end of file).")
    end
  end

  local function is_inside_alt_wrapper(filepath, line)
    local ranges = struct_alt_ranges[filepath]
    if ranges then
      for _, r in ipairs(ranges) do
        if line >= r.start_line and line <= r.end_line then
          return true
        end
      end
    end
    local nearby = tag_wraps_by_file[filepath]
    if nearby then
      for _, ln in ipairs(nearby) do
        if line >= ln and (line - ln) <= 3 then
          return true
        end
      end
    end
    return false
  end

  -- 3. FIG family (UA-FIG-001 .. UA-FIG-005)
  local custom_graphics = (config and config.custom_graphics) or {}
  for _, cmd in ipairs(project.commands) do
    if cmd.name == "includegraphics" then
      local kv = lexer.parse_keyval(cmd.opt_args[1] or "")
      local img_path = cmd.args[1] or ""
      local is_artifact = (kv["artifact"] ~= nil and kv["artifact"] ~= "false")
      if not is_artifact then
        non_artifact_graphics_by_file[cmd.file] = non_artifact_graphics_by_file[cmd.file] or {}
        local g = non_artifact_graphics_by_file[cmd.file]
        g[#g + 1] = cmd.line

        if kv["alt"] == nil then
          if not is_inside_alt_wrapper(cmd.file, cmd.line) then
            emit(diags, project, config, "UA-FIG-001", cmd.file, cmd.line, cmd.col,
              "\\includegraphics lacks 'alt={...}' or 'artifact' key.")
          end
        else
          local alt_str = type(kv["alt"]) == "string" and kv["alt"] or ""
          if trim(alt_str) == "" then
            emit(diags, project, config, "UA-FIG-002", cmd.file, cmd.line, cmd.col,
              "\\includegraphics has empty or whitespace-only 'alt={...}'.")
          elseif is_placeholder_alt(alt_str, img_path) then
            emit(diags, project, config, "UA-FIG-003", cmd.file, cmd.line, cmd.col,
              "\\includegraphics uses placeholder/filename alt text: '" .. trim(alt_str) .. "'.")
          end
        end
      end
    elseif custom_graphics[cmd.name] then
      local spec = custom_graphics[cmd.name]
      local img_path = cmd.args[spec.path_arg or 1] or ""
      local alt_val = nil
      local is_artifact = false
      if spec.opt_alt then
        local kv = lexer.parse_keyval(cmd.opt_args[1] or "")
        is_artifact = (kv["artifact"] ~= nil and kv["artifact"] ~= "false")
        alt_val = kv["alt"]
      elseif spec.alt_arg then
        alt_val = cmd.args[spec.alt_arg]
      end

      if not is_artifact then
        non_artifact_graphics_by_file[cmd.file] = non_artifact_graphics_by_file[cmd.file] or {}
        local g = non_artifact_graphics_by_file[cmd.file]
        g[#g + 1] = cmd.line

        if alt_val == nil then
          if not is_inside_alt_wrapper(cmd.file, cmd.line) then
            emit(diags, project, config, "UA-FIG-001", cmd.file, cmd.line, cmd.col,
              "Custom graphic macro '\\" .. cmd.name .. "' is missing required alt text argument.")
          end
        elseif trim(tostring(alt_val)) == "" then
          emit(diags, project, config, "UA-FIG-002", cmd.file, cmd.line, cmd.col,
            "Custom graphic macro '\\" .. cmd.name .. "' has empty alt text.")
        elseif is_placeholder_alt(tostring(alt_val), img_path) then
          emit(diags, project, config, "UA-FIG-003", cmd.file, cmd.line, cmd.col,
            "Custom graphic macro '\\" .. cmd.name .. "' uses placeholder alt text: '" .. trim(tostring(alt_val)) .. "'.")
        end
      end
    end
  end

  for _, env in ipairs(project.environments) do
    if DRAWING_ENVS[env.name] then
      local kv = lexer.parse_keyval(env.opt_args[1] or "")
      local is_artifact = (kv["artifact"] ~= nil and kv["artifact"] ~= "false")
      local has_opt_alt = (type(kv["alt"]) == "string" and trim(kv["alt"]) ~= "")
      if not is_artifact then
        non_artifact_graphics_by_file[env.file] = non_artifact_graphics_by_file[env.file] or {}
        local g = non_artifact_graphics_by_file[env.file]
        g[#g + 1] = env.line
      end
      if not is_artifact and not has_opt_alt and not is_inside_alt_wrapper(env.file, env.line) then
        emit(diags, project, config, "UA-FIG-004", env.file, env.line, env.col,
          "Drawing environment '" .. env.name .. "' lacks alt text or artifact tagging wrapper.")
      end
    end
  end

  for _, env in ipairs(project.environments) do
    if env.name == "figure" or env.name == "figure*" then
      local has_graphic = false
      local glist = non_artifact_graphics_by_file[env.file] or {}
      for _, gln in ipairs(glist) do
        if gln >= env.line and gln <= env.end_line then
          has_graphic = true
          break
        end
      end
      local has_caption = false
      local clist = captions_by_file[env.file] or {}
      for _, ccmd in ipairs(clist) do
        if ccmd.line >= env.line and ccmd.line <= env.end_line then
          has_caption = true
          break
        end
      end
      if has_graphic and not has_caption then
        emit(diags, project, config, "UA-FIG-005", env.file, env.line, env.col,
          "Non-artifact '" .. env.name .. "' environment contains graphic(s) without \\caption.")
      end
    end
  end

  -- 4. TAB family (UA-TAB-001 .. UA-TAB-005)
  local table_floats_by_file = {}
  for _, env in ipairs(project.environments) do
    if env.name == "table" or env.name == "table*" then
      table_floats_by_file[env.file] = table_floats_by_file[env.file] or {}
      local lst = table_floats_by_file[env.file]
      lst[#lst + 1] = env
    end
  end

  local function find_enclosing_table_float(env)
    local floats = table_floats_by_file[env.file] or {}
    for _, fl in ipairs(floats) do
      if env.line >= fl.line and env.end_line <= fl.end_line then
        return fl
      end
    end
    return nil
  end

  local function find_active_table_setup(env, enclosing_float)
    local best = nil
    local min_line = enclosing_float and enclosing_float.line or math.max(1, env.line - 5)
    local setups = table_setups_by_file[env.file] or {}
    for _, s in ipairs(setups) do
      if s.line >= min_line and s.line <= env.line then
        best = s
      end
    end
    return best or preamble_table_setup
  end

  for _, env in ipairs(project.environments) do
    if is_table_env(env.name, config) then
      local is_nested = false
      for _, pname in ipairs(env.parent_envs) do
        if is_table_env(pname, config) then
          is_nested = true
          break
        end
      end

      local enclosing_float = find_enclosing_table_float(env)
      local setup = find_active_table_setup(env, enclosing_float)

      if is_nested then
        emit(diags, project, config, "UA-TAB-004", env.file, env.line, env.col,
          "Nested '" .. env.name .. "' inside another table environment breaks simple table tagging.")
      elseif env.in_author_or_title then
        if not (setup and setup.presentation) then
          emit(diags, project, config, "UA-TAB-005", env.file, env.line, env.col,
            "Layout '" .. env.name .. "' inside \\author/\\title/titlepage lacks table/tagging=presentation.")
        end
      else
        if not setup then
          emit(diags, project, config, "UA-TAB-001", env.file, env.line, env.col,
            "Table environment '" .. env.name .. "' lacks nearby \\tagpdfsetup{table/header-rows=...} or presentation declaration.")
        else
          local has_caption = false
          local cap_start = enclosing_float and enclosing_float.line or env.line
          local cap_end = enclosing_float and enclosing_float.end_line or env.end_line
          for _, ccmd in ipairs(captions_by_file[env.file] or {}) do
            if ccmd.line >= cap_start and ccmd.line <= cap_end then
              has_caption = true
              break
            end
          end
          if has_caption and not setup.presentation and tostring(setup.header_rows or "") == "0"
             and (not setup.header_cols or tostring(setup.header_cols) == "0") then
            emit(diags, project, config, "UA-TAB-002", env.file, env.line, env.col,
              "Captioned data table '" .. env.name .. "' specifies table/header-rows=0 without header columns.")
          end
        end
      end

      -- UA-TAB-003: check for \multicolumn or \multirow inside this table
      local doc = project.docs_by_file[env.file]
      if doc then
        for _, cmd in ipairs(doc.commands) do
          if (cmd.name == "multicolumn" or cmd.name == "multirow")
             and cmd.line >= env.line and cmd.line <= env.end_line then
            emit(diags, project, config, "UA-TAB-003", cmd.file, cmd.line, cmd.col,
              "Table '" .. env.name .. "' uses \\" .. cmd.name .. "; audit compiled cell header scopes.")
            break
          end
        end
      end
    end
  end

  -- 5. STR family (UA-STR-001 .. UA-STR-006)
  local prev_heading_level = nil
  local prev_heading_name = nil

  for _, cmd in ipairs(project.commands) do
    local hlevel = HEADING_LEVELS[cmd.name]
    if hlevel ~= nil then
      local title_arg = trim(cmd.args[1] or "")
      if title_arg == "" then
        emit(diags, project, config, "UA-STR-002", cmd.file, cmd.line, cmd.col,
          "Sectioning command '\\" .. cmd.name .. "' has an empty title.")
      end
      if prev_heading_level ~= nil and hlevel > (prev_heading_level + 1) then
        emit(diags, project, config, "UA-STR-001", cmd.file, cmd.line, cmd.col,
          "Skipped heading level: jumped from \\" .. tostring(prev_heading_name) .. " to \\" .. cmd.name .. ".")
      end
      prev_heading_level = hlevel
      prev_heading_name = cmd.name
    elseif cmd.name == "href" then
      local anchor = trim(cmd.args[2] or "")
      local anchor_norm = anchor:lower():gsub("[%.,:;!?]+$", "")
      if anchor_norm == "" or GENERIC_LINK_TEXT[anchor_norm]
         or anchor_norm:match("^https?://") or anchor_norm:match("^www%.") then
        emit(diags, project, config, "UA-STR-004", cmd.file, cmd.line, cmd.col,
          "\\href uses non-descriptive or bare-URL link text: '" .. anchor .. "'.")
      end
    elseif cmd.name == "textcolor" then
      if not cmd.in_semantic_emphasis then
        emit(diags, project, config, "UA-STR-006", cmd.file, cmd.line, cmd.col,
          "\\textcolor used without a semantic emphasis wrapper (\\emph, \\textbf, heading, or caption).")
      end
    end
  end

  for _, dm in ipairs(project.dollar_display_math) do
    emit(diags, project, config, "UA-STR-003", dm.file, dm.line, dm.col,
      "Plain-TeX $$...$$ display math bypasses LaTeX math tagging hooks.")
  end

  for _, ph in ipairs(project.pseudo_headings) do
    emit(diags, project, config, "UA-STR-005", ph.file, ph.line, ph.col,
      "Standalone visual pseudo-heading detected (\\noindent with bold + large font size).")
  end

  return diags
end

return M
