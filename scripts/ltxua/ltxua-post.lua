-- ltxua-post.lua — Mode 2 post-compile correlator (.log, show-pdf-tags XML, veraPDF JSON)
-- Copyright (c) 2026 Matan1986
-- License: MIT

local cfgmod = require("ltxua-config")

local M = {}

M.RULE_CATALOG = {
  ["UA-POST-001"] = {
    id = "UA-POST-001", family = "POST", severity = "error",
    title = "Post-compile .log tagpdf / socket structure error",
    reference = "LaTeX tagpdf / pdfmanagement (.log)",
    hint = "Inspect the flagged tagpdf/socket error and close open structure/MC groups or update incompatible macros.",
  },
  ["UA-POST-002"] = {
    id = "UA-POST-002", family = "POST", severity = "warning",
    title = "Post-compile .log luamml or Unicode mapping warning",
    reference = "LaTeX luamml / Unicode ActualText (.log)",
    hint = "Provide explicit ActualText/alt or adjust math/font setup for clean LuaLaTeX Unicode mapping.",
  },
  ["UA-POST-003"] = {
    id = "UA-POST-003", family = "POST", severity = "error",
    title = "Compiled PDF structure tree Figure/Table/Formula accessibility defect",
    reference = "ISO 14289-2 §8.2.5.26 / §8.2.5.20 (show-pdf-tags XML)",
    hint = "Add alt={...} on figures, header-rows on tables, or MathML-SE/ActualText on formulas.",
  },
  ["UA-POST-004"] = {
    id = "UA-POST-004", family = "POST", severity = "error",
    title = "Compiled PDF structure tree heading skip or missing root Lang/Title",
    reference = "ISO 14289-2 §8.2.5.12 / §8.2.5.14 / §8.8 (show-pdf-tags XML)",
    hint = "Fix skipped heading levels or set lang=... and pdftitle={...} in \\DocumentMetadata / \\hypersetup.",
  },
  ["UA-POST-005"] = {
    id = "UA-POST-005", family = "POST", severity = "error",
    title = "veraPDF ISO 14289-2:2024 validation failure mapped to LaTeX",
    reference = "ISO 14289-2:2024 (veraPDF JSON)",
    hint = "Follow the mapped LaTeX-native remediation hint and re-validate compiled PDF.",
  },
}

-- 25 LaTeX-relevant ISO 14289-2:2024 (PDF/UA-2) clause mappings
M.VERAPDF_CLAUSE_MAP = {
  ["8.2.5.26"] = { kind = "figure_or_table", hint = "Ensure Figures have alt={...} (or artifact) and Tables define header rows (table/header-rows={1})." },
  ["8.2.5.12"] = { kind = "heading", hint = "Maintain strict sequential heading hierarchy (\\section -> \\subsection -> \\subsubsection) without skips." },
  ["8.2.5.14"] = { kind = "document", hint = "Set a valid BCP-47 language in \\DocumentMetadata{lang=en-US}." },
  ["8.2.5.20"] = { kind = "formula", hint = "Enable tagging-setup={math/setup=mathml-SE} under LuaLaTeX or provide alt/ActualText on formulas." },
  ["8.8"]      = { kind = "document", hint = "Set document title via \\title{...} and \\hypersetup{pdftitle={...}, pdfdisplaydoctitle=true}." },
  ["8.2.1"]    = { kind = "document", hint = "Declare \\DocumentMetadata{pdfversion=2.0, pdfstandard=ua-2, tagging=on} before \\documentclass." },
  ["8.2.2"]    = { kind = "document", hint = "Ensure all non-decorative content is tagged and decorative rules/headers are marked as artifacts." },
  ["8.2.3"]    = { kind = "document", hint = "Avoid raw \\pdfliteral/\\special content outside tagged MC or artifact containers." },
  ["8.2.4"]    = { kind = "document", hint = "Check structure tree role mappings and avoid incompatible packages overriding LaTeX sockets." },
  ["8.2.5.1"]  = { kind = "document", hint = "Verify root <Document> structure element exists via \\DocumentMetadata{tagging=on}." },
  ["8.2.5.2"]  = { kind = "document", hint = "Verify standard PDF 2.0 namespace usage via updated TeX Live pdfmanagement/tagpdf." },
  ["8.2.5.7"]  = { kind = "table", hint = "Ensure table rows (<TR>) and header cells (<TH>) follow valid PDF 2.0 table nesting." },
  ["8.2.5.8"]  = { kind = "document", hint = "Use standard LaTeX list environments (itemize/enumerate/description) compatible with tagging." },
  ["8.2.5.11"] = { kind = "document", hint = "Check caption placement inside figure/table environments for valid <Caption> structure." },
  ["8.2.5.13"] = { kind = "document", hint = "Ensure footnotes/endnotes use tagging-compatible note structures." },
  ["8.2.5.16"] = { kind = "document", hint = "Check Table of Contents generation with a tagging-compatible class/package." },
  ["8.2.5.21"] = { kind = "document", hint = "Ensure block quotations use standard LaTeX quote/quotation environments." },
  ["8.2.5.25"] = { kind = "figure", hint = "Provide alt={...} on \\includegraphics or wrap vector graphics in tagged Figure with alt." },
  ["8.2.5.27"] = { kind = "table", hint = "Add Scope/Headers via \\tagpdfsetup{table/header-rows={1}} and verify \\multicolumn spans." },
  ["8.2.5.28"] = { kind = "formula", hint = "Verify MathML Associated File / MathML-SE output under LuaLaTeX." },
  ["8.4.5.7"]  = { kind = "document", hint = "Use Unicode OpenType fonts via fontspec under LuaLaTeX so every glyph maps cleanly to Unicode." },
  ["8.4.5.8"]  = { kind = "document", hint = "Avoid Type 3 bitmap fonts; use scalable OpenType/Type 1 fonts with full ToUnicode maps." },
  ["8.9.1"]    = { kind = "link", hint = "Ensure link annotations (\\href, \\ref) are properly nested inside <Link> structure elements via hyperref." },
  ["8.9.2"]    = { kind = "link", hint = "Provide descriptive link contents or /Contents alt text on link annotations." },
  ["8.11"]     = { kind = "document", hint = "Ensure XMP metadata stream declares PDF/UA-2 identification via \\DocumentMetadata{pdfstandard=ua-2}." },
}

local function trim(s)
  if type(s) ~= "string" then
    return ""
  end
  return (s:gsub("^%s+", ""):gsub("%s+$", ""))
end

local function norm_text(s)
  return trim(tostring(s or "")):lower():gsub("%s+", " ")
end

local function read_file(path)
  local fh, err = io.open(path, "r")
  if not fh then
    return nil, err
  end
  local data = fh:read("*a")
  fh:close()
  return data, nil
end

local function emit_post(diags, project, config, rule_id, file, line, col, message, confidence, custom_hint)
  local meta = M.RULE_CATALOG[rule_id]
  if not meta then
    return
  end
  local doc = project and project.docs_by_file and project.docs_by_file[file] or nil
  local pragmas = doc and doc.pragmas or nil
  if cfgmod.is_suppressed(rule_id, line or 1, pragmas, config) then
    return
  end
  diags[#diags + 1] = {
    rule_id = rule_id,
    family = meta.family,
    severity = cfgmod.effective_severity(rule_id, meta.severity, config),
    file = file or (project and project.root or "<unknown>"),
    line = line or 1,
    col = col or 1,
    message = message,
    reference = meta.reference,
    hint = custom_hint or meta.hint,
    confidence = confidence or "approximate",
    source = "post",
  }
end

-- Build source correlation index from Mode 1 parsed project
function M.build_source_index(project)
  local idx = {
    root = project.root,
    docmeta = nil,
    title = nil,
    figures = {},
    tables = {},
    headings = {},
    formulas = {},
    links = {},
  }

  local captions_by_file = {}
  for _, cmd in ipairs(project.commands) do
    if cmd.name == "DocumentMetadata" and not idx.docmeta then
      idx.docmeta = { file = cmd.file, line = cmd.line, col = cmd.col }
    elseif (cmd.name == "title" or cmd.name == "hypersetup") and not idx.title then
      idx.title = { file = cmd.file, line = cmd.line, col = cmd.col }
    elseif cmd.name == "caption" or cmd.name == "captionof" then
      captions_by_file[cmd.file] = captions_by_file[cmd.file] or {}
      local t = captions_by_file[cmd.file]
      local cap_text = cmd.name == "captionof" and (cmd.args[2] or "") or (cmd.args[1] or "")
      t[#t + 1] = { line = cmd.line, col = cmd.col, text = trim(cap_text) }
    elseif cmd.name == "href" then
      idx.links[#idx.links + 1] = { file = cmd.file, line = cmd.line, col = cmd.col, text = trim(cmd.args[2] or "") }
    elseif cmd.name == "section" or cmd.name == "section*"
        or cmd.name == "subsection" or cmd.name == "subsection*"
        or cmd.name == "subsubsection" or cmd.name == "subsubsection*"
        or cmd.name == "chapter" or cmd.name == "chapter*"
        or cmd.name == "part" or cmd.name == "part*" then
      idx.headings[#idx.headings + 1] = {
        file = cmd.file,
        line = cmd.line,
        col = cmd.col,
        cmd = cmd.name,
        text = trim(cmd.args[1] or ""),
      }
    end
  end

  local function find_caption_in_span(file, start_line, end_line)
    for _, c in ipairs(captions_by_file[file] or {}) do
      if c.line >= start_line and c.line <= end_line then
        return c.text
      end
    end
    return ""
  end

  -- Collect figures (prefer enclosing figure env caption if present)
  local figure_envs = {}
  local table_envs = {}
  for _, env in ipairs(project.environments) do
    if env.name == "figure" or env.name == "figure*" then
      figure_envs[#figure_envs + 1] = env
    elseif env.name == "table" or env.name == "table*" then
      table_envs[#table_envs + 1] = env
    elseif env.name == "equation" or env.name == "equation*"
        or env.name == "align" or env.name == "align*"
        or env.name == "gather" or env.name == "gather*" then
      idx.formulas[#idx.formulas + 1] = { file = env.file, line = env.line, col = env.col }
    end
  end

  for _, cmd in ipairs(project.commands) do
    if cmd.name == "includegraphics" then
      local cap = ""
      for _, fenv in ipairs(figure_envs) do
        if fenv.file == cmd.file and cmd.line >= fenv.line and cmd.line <= fenv.end_line then
          cap = find_caption_in_span(fenv.file, fenv.line, fenv.end_line)
          break
        end
      end
      idx.figures[#idx.figures + 1] = {
        file = cmd.file,
        line = cmd.line,
        col = cmd.col,
        caption = cap,
      }
    end
  end
  for _, env in ipairs(project.environments) do
    if env.name == "tikzpicture" or env.name == "pgfpicture" or env.name == "circuitikz" then
      local cap = ""
      for _, fenv in ipairs(figure_envs) do
        if fenv.file == env.file and env.line >= fenv.line and env.line <= fenv.end_line then
          cap = find_caption_in_span(fenv.file, fenv.line, fenv.end_line)
          break
        end
      end
      idx.figures[#idx.figures + 1] = {
        file = env.file,
        line = env.line,
        col = env.col,
        caption = cap,
      }
    elseif env.name == "tabular" or env.name == "tabular*" or env.name == "tabularx" or env.name == "longtable" then
      local cap = ""
      for _, tenv in ipairs(table_envs) do
        if tenv.file == env.file and env.line >= tenv.line and env.line <= tenv.end_line then
          cap = find_caption_in_span(tenv.file, tenv.line, tenv.end_line)
          break
        end
      end
      if cap == "" and env.name == "longtable" then
        cap = find_caption_in_span(env.file, env.line, env.end_line)
      end
      idx.tables[#idx.tables + 1] = {
        file = env.file,
        line = env.line,
        col = env.col,
        caption = cap,
      }
    end
  end
  for _, dm in ipairs(project.dollar_display_math) do
    idx.formulas[#idx.formulas + 1] = { file = dm.file, line = dm.line, col = dm.col }
  end

  return idx
end

-- Content-first then sequential k-th fallback correlation
local function correlate_item(items, text_hint, seq_index, root_file)
  local hint_norm = norm_text(text_hint)
  if hint_norm ~= "" then
    for _, item in ipairs(items) do
      local candidate = norm_text(item.caption or item.text or "")
      if candidate ~= "" and (candidate == hint_norm
         or candidate:find(hint_norm, 1, true)
         or hint_norm:find(candidate, 1, true)) then
        return item.file, item.line, item.col, "exact"
      end
    end
  end

  if seq_index and items[seq_index] then
    local item = items[seq_index]
    return item.file, item.line, item.col, "approximate"
  end

  return root_file, 1, 1, "approximate"
end

-- 1. .log parser (UA-POST-001, UA-POST-002) with TeX file include-stack
function M.audit_log(log_path, project, config, diags)
  local content, err = read_file(log_path)
  if not content then
    return nil, "Cannot read .log file: " .. tostring(err)
  end

  local file_stack = { project.root }
  local lines = {}
  for ln in (content .. "\n"):gmatch("([^\r\n]*)\r?\n") do
    lines[#lines + 1] = ln
  end

  local function resolve_stack_file(raw_f)
    local clean = raw_f:gsub("\\", "/"):gsub("^%./", "")
    for _, pf in ipairs(project.files) do
      if pf == clean or pf:sub(-#clean) == clean then
        return pf
      end
    end
    return clean
  end

  for i = 1, #lines do
    local line = lines[i]
    -- Update TeX file stack on (./path.tex or (/path.tex and closing )
    for path in line:gmatch("%((%.?/[^%(%)%s]+%.tex)") do
      file_stack[#file_stack + 1] = resolve_stack_file(path)
    end
    if line:match("^%s*%)") and #file_stack > 1 then
      file_stack[#file_stack] = nil
    end

    local cur_file = file_stack[#file_stack] or project.root
    local next_line = lines[i + 1] or ""
    local line_num = tonumber(line:match("on input line (%d+)"))
      or tonumber(next_line:match("on input line (%d+)"))
      or tonumber(line:match("^l%.(%d+)"))
    local conf = line_num and "exact" or "approximate"

    -- UA-POST-001: tagpdf / latex-lab / pdfmanagement structure & socket errors
    if line:match("Package tagpdf Error:")
       or line:match("tagpdf Warning:.*not closed")
       or line:match("tagpdf Warning:.*already open")
       or line:match("tagpdf Warning:.*socket")
       or line:match("structure stack not empty")
       or line:match("pdfmanagement Warning:.*conflict")
       or line:match("LaTeX socket.*conflict") then
      emit_post(diags, project, config, "UA-POST-001", cur_file, line_num or 1, 1,
        "Log diagnostic: " .. trim(line), conf)

    -- UA-POST-002: luamml / Unicode / ActualText / Missing character warnings
    elseif line:match("luamml Warning:")
        or line:match("Missing character:")
        or line:match("ToUnicode")
        or line:match("ActualText")
        or line:match("cannot map glyph") then
      emit_post(diags, project, config, "UA-POST-002", cur_file, line_num or 1, 1,
        "Log Unicode/math diagnostic: " .. trim(line), conf)
    end
  end

  return true, nil
end

-- Pure-Lua streaming XML parser for show-pdf-tags --xml
local function parse_xml_attrs(attr_str)
  local attrs = {}
  for k, q, v in attr_str:gmatch("([%w_:%-]+)%s*=%s*([\"'])(.-)%2") do
    attrs[k] = v
  end
  return attrs
end

local function parse_xml(xml_text)
  local root = { tag = "__root__", attrs = {}, children = {}, text = "" }
  local stack = { root }
  local pos = 1
  local n = #xml_text

  while pos <= n do
    local lt = xml_text:find("<", pos, true)
    if not lt then
      local tail = xml_text:sub(pos)
      stack[#stack].text = stack[#stack].text .. tail
      break
    end
    if lt > pos then
      stack[#stack].text = stack[#stack].text .. xml_text:sub(pos, lt - 1)
    end

    if xml_text:sub(lt, lt + 3) == "<!--" then
      local close = xml_text:find("-->", lt + 4, true)
      pos = close and (close + 3) or (n + 1)
    elseif xml_text:sub(lt, lt + 1) == "<?" then
      local close = xml_text:find("?>", lt + 2, true)
      pos = close and (close + 2) or (n + 1)
    elseif xml_text:sub(lt, lt + 1) == "</" then
      local gt = xml_text:find(">", lt + 2, true)
      if not gt then
        break
      end
      local close_tag = trim(xml_text:sub(lt + 2, gt - 1))
      if #stack > 1 and stack[#stack].tag == close_tag then
        stack[#stack] = nil
      elseif #stack > 1 then
        for s = #stack, 2, -1 do
          if stack[s].tag == close_tag then
            while #stack >= s do
              stack[#stack] = nil
            end
            break
          end
        end
      end
      pos = gt + 1
    else
      local gt = xml_text:find(">", lt + 1, true)
      if not gt then
        break
      end
      local raw_inside = xml_text:sub(lt + 1, gt - 1)
      local self_close = false
      if raw_inside:sub(-1, -1) == "/" then
        self_close = true
        raw_inside = raw_inside:sub(1, -2)
      end
      local tag_name, rest = raw_inside:match("^%s*([%w_:%-]+)(.*)$")
      if tag_name then
        local node = {
          tag = tag_name,
          attrs = parse_xml_attrs(rest or ""),
          children = {},
          text = "",
        }
        local parent = stack[#stack]
        parent.children[#parent.children + 1] = node
        if not self_close then
          stack[#stack + 1] = node
        end
      end
      pos = gt + 1
    end
  end

  return root
end

local function node_text_recursive(node)
  local parts = { trim(node.text or "") }
  for _, ch in ipairs(node.children) do
    local sub = node_text_recursive(ch)
    if sub ~= "" then
      parts[#parts + 1] = sub
    end
  end
  return trim(table.concat(parts, " "))
end

local function has_descendant_tag(node, target_tags)
  for _, ch in ipairs(node.children) do
    if target_tags[ch.tag] then
      return true
    end
    if has_descendant_tag(ch, target_tags) then
      return true
    end
  end
  return false
end

local function find_caption_hint(node, parent)
  for _, ch in ipairs(node.children) do
    if ch.tag == "Caption" then
      return node_text_recursive(ch)
    end
  end
  if parent then
    for _, sib in ipairs(parent.children) do
      if sib.tag == "Caption" then
        return node_text_recursive(sib)
      end
    end
  end
  return ""
end

-- 2. show-pdf-tags --xml audit (UA-POST-003, UA-POST-004)
function M.audit_tags_xml(xml_path, project, source_index, config, diags)
  local content, err = read_file(xml_path)
  if not content then
    return nil, "Cannot read tags XML file: " .. tostring(err)
  end

  local tree = parse_xml(content)
  local fig_seq = 0
  local tab_seq = 0
  local form_seq = 0
  local head_seq = 0
  local prev_hlevel = nil

  local function walk(node, parent)
    local tag = node.tag
    local attrs = node.attrs or {}

    if tag == "Document" then
      local lang = trim(attrs["Lang"] or attrs["xml:lang"] or attrs["lang"] or "")
      local title = trim(attrs["Title"] or attrs["title"] or "")
      local dloc = source_index.docmeta or { file = project.root, line = 1, col = 1 }
      if lang == "" then
        emit_post(diags, project, config, "UA-POST-004", dloc.file, dloc.line, dloc.col,
          "Compiled PDF root <Document> is missing Lang attribute.", "exact",
          "Set lang=en-US (or appropriate BCP-47 tag) in \\DocumentMetadata{...}.")
      end
      if title == "" then
        local tloc = source_index.title or dloc
        emit_post(diags, project, config, "UA-POST-004", tloc.file, tloc.line, tloc.col,
          "Compiled PDF root <Document> is missing Title attribute.", "exact",
          "Define \\title{...} or \\hypersetup{pdftitle={...}}.")
      end
    elseif tag == "Figure" then
      fig_seq = fig_seq + 1
      local alt = trim(attrs["Alt"] or attrs["alt"] or "")
      local actual = trim(attrs["ActualText"] or attrs["actualtext"] or "")
      local role = (attrs["role"] or ""):lower()
      if role ~= "artifact" and alt == "" and actual == "" then
        local cap_hint = find_caption_hint(node, parent)
        local f, l, c, conf = correlate_item(source_index.figures, cap_hint, fig_seq, project.root)
        emit_post(diags, project, config, "UA-POST-003", f, l, c,
          "Compiled PDF <Figure> (#" .. fig_seq .. ") lacks Alt and ActualText attributes.", conf,
          "Add alt={concise description} or artifact to the corresponding \\includegraphics or drawing.")
      end
    elseif tag == "Table" then
      tab_seq = tab_seq + 1
      if not has_descendant_tag(node, { TH = true }) then
        local cap_hint = find_caption_hint(node, parent)
        local f, l, c, conf = correlate_item(source_index.tables, cap_hint, tab_seq, project.root)
        emit_post(diags, project, config, "UA-POST-003", f, l, c,
          "Compiled PDF <Table> (#" .. tab_seq .. ") contains no <TH> header cells.", conf,
          "Declare header rows via \\tagpdfsetup{table/header-rows={1}} (or table/tagging=presentation for layout grids).")
      end
    elseif tag == "Formula" then
      form_seq = form_seq + 1
      local alt = trim(attrs["Alt"] or attrs["ActualText"] or "")
      local af = trim(attrs["AF"] or "")
      local has_mml = (af ~= "") or has_descendant_tag(node, { math = true, MathML = true })
      if not has_mml and alt == "" then
        local f, l, c, conf = correlate_item(source_index.formulas, "", form_seq, project.root)
        emit_post(diags, project, config, "UA-POST-003", f, l, c,
          "Compiled PDF <Formula> (#" .. form_seq .. ") lacks MathML Associated File and ActualText/Alt.", conf,
          "Enable tagging-setup={math/setup=mathml-SE} under LuaLaTeX or supply ActualText.")
      end
    else
      local hnum = tag:match("^H([1-6])$")
      if hnum then
        local lvl = tonumber(hnum)
        head_seq = head_seq + 1
        if prev_hlevel and lvl > (prev_hlevel + 1) then
          local htext = node_text_recursive(node)
          local f, l, c, conf = correlate_item(source_index.headings, htext, head_seq, project.root)
          emit_post(diags, project, config, "UA-POST-004", f, l, c,
            "Compiled PDF heading skip: <H" .. prev_hlevel .. "> followed by <H" .. lvl .. "> ('" .. htext .. "').",
            conf, "Fix skipped sectioning hierarchy so headings increase by at most one level at a time.")
        end
        prev_hlevel = lvl
      end
    end

    for _, ch in ipairs(node.children) do
      walk(ch, node)
    end
  end

  walk(tree, nil)
  return true, nil
end

-- Pure-Lua recursive-descent JSON parser (for veraPDF JSON reports)
local function parse_json(str)
  local pos = 1
  local n = #str

  local function skip_ws()
    while pos <= n do
      local ch = str:sub(pos, pos)
      if ch == " " or ch == "\t" or ch == "\r" or ch == "\n" then
        pos = pos + 1
      else
        break
      end
    end
  end

  local parse_val

  local function parse_str()
    pos = pos + 1 -- skip opening "
    local out = {}
    while pos <= n do
      local ch = str:sub(pos, pos)
      if ch == '"' then
        pos = pos + 1
        return table.concat(out)
      elseif ch == "\\" then
        pos = pos + 1
        local esc = str:sub(pos, pos)
        if esc == '"' or esc == "\\" or esc == "/" then
          out[#out + 1] = esc
        elseif esc == "n" then
          out[#out + 1] = "\n"
        elseif esc == "r" then
          out[#out + 1] = "\r"
        elseif esc == "t" then
          out[#out + 1] = "\t"
        elseif esc == "b" then
          out[#out + 1] = "\b"
        elseif esc == "f" then
          out[#out + 1] = "\f"
        elseif esc == "u" then
          local hex = str:sub(pos + 1, pos + 4)
          local cp = tonumber(hex, 16)
          if cp and cp < 128 then
            out[#out + 1] = string.char(cp)
          else
            out[#out + 1] = "?"
          end
          pos = pos + 4
        end
        pos = pos + 1
      else
        out[#out + 1] = ch
        pos = pos + 1
      end
    end
    return nil, "Unterminated JSON string"
  end

  local function parse_num()
    local s, e = str:find("^%-?%d+%.?%d*[eE]?[%+%-]?%d*", pos)
    if not s then
      return nil, "Invalid JSON number"
    end
    local num = tonumber(str:sub(s, e))
    pos = e + 1
    return num
  end

  local function parse_arr()
    pos = pos + 1 -- skip [
    local arr = {}
    skip_ws()
    if str:sub(pos, pos) == "]" then
      pos = pos + 1
      return arr
    end
    while pos <= n do
      skip_ws()
      local v, err = parse_val()
      if err then
        return nil, err
      end
      arr[#arr + 1] = v
      skip_ws()
      local ch = str:sub(pos, pos)
      if ch == "," then
        pos = pos + 1
      elseif ch == "]" then
        pos = pos + 1
        return arr
      else
        return nil, "Expected ',' or ']' in JSON array"
      end
    end
    return nil, "Unterminated JSON array"
  end

  local function parse_obj()
    pos = pos + 1 -- skip {
    local obj = {}
    skip_ws()
    if str:sub(pos, pos) == "}" then
      pos = pos + 1
      return obj
    end
    while pos <= n do
      skip_ws()
      if str:sub(pos, pos) ~= '"' then
        return nil, "Expected string key in JSON object"
      end
      local k, kerr = parse_str()
      if kerr then
        return nil, kerr
      end
      skip_ws()
      if str:sub(pos, pos) ~= ":" then
        return nil, "Expected ':' in JSON object"
      end
      pos = pos + 1
      skip_ws()
      local v, verr = parse_val()
      if verr then
        return nil, verr
      end
      obj[k] = v
      skip_ws()
      local ch = str:sub(pos, pos)
      if ch == "," then
        pos = pos + 1
      elseif ch == "}" then
        pos = pos + 1
        return obj
      else
        return nil, "Expected ',' or '}' in JSON object"
      end
    end
    return nil, "Unterminated JSON object"
  end

  parse_val = function()
    skip_ws()
    local ch = str:sub(pos, pos)
    if ch == '"' then
      return parse_str()
    elseif ch == "{" then
      return parse_obj()
    elseif ch == "[" then
      return parse_arr()
    elseif str:sub(pos, pos + 3) == "true" then
      pos = pos + 4
      return true
    elseif str:sub(pos, pos + 4) == "false" then
      pos = pos + 5
      return false
    elseif str:sub(pos, pos + 3) == "null" then
      pos = pos + 4
      return nil
    elseif ch == "-" or ch:match("%d") then
      return parse_num()
    end
    return nil, "Unexpected JSON character at pos " .. pos
  end

  return parse_val()
end

M.parse_json = parse_json

local function lookup_clause_mapping(clause)
  local c = tostring(clause or "")
  if M.VERAPDF_CLAUSE_MAP[c] then
    return M.VERAPDF_CLAUSE_MAP[c]
  end
  for prefix, info in pairs(M.VERAPDF_CLAUSE_MAP) do
    if c:sub(1, #prefix) == prefix then
      return info
    end
  end
  return { kind = "document", hint = M.RULE_CATALOG["UA-POST-005"].hint }
end

-- 3. veraPDF JSON audit (UA-POST-005)
function M.audit_verapdf_json(json_path, project, source_index, config, diags)
  local content, err = read_file(json_path)
  if not content then
    return nil, "Cannot read veraPDF JSON file: " .. tostring(err)
  end

  local parsed, jerr = parse_json(content)
  if jerr or type(parsed) ~= "table" then
    return nil, "Invalid veraPDF JSON: " .. tostring(jerr)
  end

  local failed_rules = {}
  if type(parsed.report) == "table" and type(parsed.report.jobs) == "table" then
    for _, job in ipairs(parsed.report.jobs) do
      local vr = job.validationResult
      if type(vr) == "table" and type(vr.details) == "table" and type(vr.details.ruleSummaries) == "table" then
        for _, rs in ipairs(vr.details.ruleSummaries) do
          if rs.ruleStatus == "FAILED" then
            failed_rules[#failed_rules + 1] = rs
          end
        end
      end
    end
  elseif type(parsed.failedRules) == "table" then
    for _, rs in ipairs(parsed.failedRules) do
      failed_rules[#failed_rules + 1] = rs
    end
  end

  for _, rule in ipairs(failed_rules) do
    local clause = tostring(rule.clause or "unknown")
    local desc = tostring(rule.description or "ISO 14289-2 validation failure")
    local mapped = lookup_clause_mapping(clause)
    local checks = type(rule.checks) == "table" and rule.checks or { {} }
    if #checks == 0 then
      checks = { {} }
    end

    for _, chk in ipairs(checks) do
      local ctx = tostring(chk.context or "")
      local cap_hint = tostring(chk.captionHint or "")
      local f, l, c, conf = project.root, 1, 1, "approximate"

      local fig_idx = tonumber(ctx:match("SEFigure%[(%d+)%]"))
      local tab_idx = tonumber(ctx:match("SETable%[(%d+)%]"))
      local h_idx = tonumber(ctx:match("SEH[1-6]%[(%d+)%]"))

      if fig_idx ~= nil then
        f, l, c, conf = correlate_item(source_index.figures, cap_hint, fig_idx + 1, project.root)
      elseif tab_idx ~= nil then
        f, l, c, conf = correlate_item(source_index.tables, cap_hint, tab_idx + 1, project.root)
      elseif h_idx ~= nil then
        f, l, c, conf = correlate_item(source_index.headings, cap_hint, h_idx + 1, project.root)
      elseif mapped.kind == "document" then
        local dloc = source_index.docmeta or { file = project.root, line = 1, col = 1 }
        f, l, c, conf = dloc.file, dloc.line, dloc.col, "exact"
      elseif mapped.kind == "figure" or mapped.kind == "figure_or_table" then
        f, l, c, conf = correlate_item(source_index.figures, cap_hint, 1, project.root)
      elseif mapped.kind == "table" then
        f, l, c, conf = correlate_item(source_index.tables, cap_hint, 1, project.root)
      elseif mapped.kind == "heading" then
        f, l, c, conf = correlate_item(source_index.headings, cap_hint, 1, project.root)
      elseif mapped.kind == "formula" then
        f, l, c, conf = correlate_item(source_index.formulas, cap_hint, 1, project.root)
      end

      emit_post(diags, project, config, "UA-POST-005", f, l, c,
        "veraPDF ISO 14289-2 clause " .. clause .. ": " .. desc, conf, mapped.hint)
    end
  end

  return true, nil
end

function M.run(project, opts, config)
  local diags = {}
  local source_index = M.build_source_index(project)

  if opts.log then
    local ok, err = M.audit_log(opts.log, project, config, diags)
    if not ok then
      return nil, err
    end
  end

  if opts.tags then
    local ok, err = M.audit_tags_xml(opts.tags, project, source_index, config, diags)
    if not ok then
      return nil, err
    end
  end

  if opts.verapdf then
    local ok, err = M.audit_verapdf_json(opts.verapdf, project, source_index, config, diags)
    if not ok then
      return nil, err
    end
  end

  return diags, nil
end

return M
