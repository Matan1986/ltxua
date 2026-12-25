-- ltxua-lexer.lua — Verbatim/comment/expl3-safe LaTeX tokenizer and key-value parser
-- Copyright (c) 2026 Matan1986
-- License: MIT

local M = {}

local ok_lpeg, lpeg = pcall(require, "lpeg")
M.has_lpeg = ok_lpeg and (type(lpeg) == "table")

local VERBATIM_ENVS = {
  verbatim = true,
  ["verbatim*"] = true,
  Verbatim = true,
  ["Verbatim*"] = true,
  lstlisting = true,
  minted = true,
  comment = true,
  filecontents = true,
  ["filecontents*"] = true,
  luacode = true,
  ["luacode*"] = true,
}

local MATH_ENVS = {
  equation = true,
  ["equation*"] = true,
  align = true,
  ["align*"] = true,
  gather = true,
  ["gather*"] = true,
  multline = true,
  ["multline*"] = true,
  flalign = true,
  ["flalign*"] = true,
  eqnarray = true,
  ["eqnarray*"] = true,
  math = true,
  displaymath = true,
}

-- Commands whose arguments are opaque data (skip scanning inside their args)
local OPAQUE_COMMANDS = {
  DocumentMetadata = { opt = 0, mand = 1 },
  documentclass = { opt = 1, mand = 1 },
  usepackage = { opt = 1, mand = 1 },
  RequirePackage = { opt = 1, mand = 1 },
  includegraphics = { opt = 1, mand = 1 },
  hypersetup = { opt = 0, mand = 1 },
  tagpdfsetup = { opt = 0, mand = 1 },
  tagstructbegin = { opt = 0, mand = 1 },
  tagmcbegin = { opt = 0, mand = 1 },
  input = { opt = 0, mand = 1 },
  include = { opt = 0, mand = 1 },
  subfile = { opt = 0, mand = 1 },
  import = { opt = 0, mand = 2 },
  subimport = { opt = 0, mand = 2 },
  href = { opt = 0, mand = 2 },
  url = { opt = 0, mand = 1 },
  label = { opt = 0, mand = 1 },
  ref = { opt = 0, mand = 1 },
  cite = { opt = 1, mand = 1 },
  textcolor = { opt = 1, mand = 2 },
  color = { opt = 1, mand = 1 },
  pdfcatalog = { opt = 0, mand = 1 },
  special = { opt = 0, mand = 1 },
  pdfliteral = { opt = 0, mand = 1 },
}

-- Container commands: capture args via lookahead, then scan inside groups
local CONTAINER_COMMANDS = {
  part = { opt = 1, mand = 1, tag = "heading" },
  ["part*"] = { opt = 0, mand = 1, tag = "heading" },
  chapter = { opt = 1, mand = 1, tag = "heading" },
  ["chapter*"] = { opt = 0, mand = 1, tag = "heading" },
  section = { opt = 1, mand = 1, tag = "heading" },
  ["section*"] = { opt = 0, mand = 1, tag = "heading" },
  subsection = { opt = 1, mand = 1, tag = "heading" },
  ["subsection*"] = { opt = 0, mand = 1, tag = "heading" },
  subsubsection = { opt = 1, mand = 1, tag = "heading" },
  ["subsubsection*"] = { opt = 0, mand = 1, tag = "heading" },
  paragraph = { opt = 1, mand = 1, tag = "heading" },
  ["paragraph*"] = { opt = 0, mand = 1, tag = "heading" },
  subparagraph = { opt = 1, mand = 1, tag = "heading" },
  ["subparagraph*"] = { opt = 0, mand = 1, tag = "heading" },
  title = { opt = 1, mand = 1, tag = "title" },
  author = { opt = 0, mand = 1, tag = "author" },
  caption = { opt = 1, mand = 1, tag = "caption" },
  captionof = { opt = 1, mand = 2, tag = "caption" },
  emph = { opt = 0, mand = 1, tag = "emphasis" },
  textbf = { opt = 0, mand = 1, tag = "emphasis" },
  textit = { opt = 0, mand = 1, tag = "emphasis" },
  underline = { opt = 0, mand = 1, tag = "emphasis" },
  multicolumn = { opt = 0, mand = 3, tag = "cell" },
  multirow = { opt = 0, mand = 3, tag = "cell" },
}

local ZERO_ARG_COMMANDS = {
  noindent = true,
  par = true,
  maketitle = true,
  tagstructend = true,
  tagmcend = true,
  tagpdfparaOn = true,
  tagpdfparaOff = true,
  ExplSyntaxOn = true,
  ExplSyntaxOff = true,
  hline = true,
  toprule = true,
  midrule = true,
  bottomrule = true,
}

local function trim(s)
  return (s:gsub("^%s+", ""):gsub("%s+$", ""))
end

local function is_escaped(text, pos)
  local bs = 0
  local i = pos - 1
  while i >= 1 and text:sub(i, i) == "\\" do
    bs = bs + 1
    i = i - 1
  end
  return (bs % 2) == 1
end

local function split_lines(text)
  local lines = {}
  local start = 1
  local len = #text
  while start <= len do
    local nl = text:find("\n", start, true)
    if nl then
      local line = text:sub(start, nl - 1):gsub("\r$", "")
      lines[#lines + 1] = line
      start = nl + 1
    else
      lines[#lines + 1] = text:sub(start):gsub("\r$", "")
      break
    end
  end
  if #lines == 0 then
    lines[1] = ""
  end
  return lines
end

-- Build line-start byte offsets for O(log N) offset -> (line, col) conversion
local function build_line_offsets(text)
  local offsets = { 1 }
  local pos = 1
  while true do
    local nl = text:find("\n", pos, true)
    if not nl then
      break
    end
    offsets[#offsets + 1] = nl + 1
    pos = nl + 1
  end
  return offsets
end

local function offset_to_line_col(offsets, pos)
  local lo, hi = 1, #offsets
  while lo <= hi do
    local mid = math.floor((lo + hi) / 2)
    if offsets[mid] <= pos then
      lo = mid + 1
    else
      hi = mid - 1
    end
  end
  local line = hi
  if line < 1 then
    line = 1
  end
  local col = pos - offsets[line] + 1
  return line, col
end

-- Strip one outer brace pair {...} if balanced
local function strip_outer_braces(s)
  s = trim(s)
  if s:sub(1, 1) == "{" and s:sub(-1, -1) == "}" then
    local depth = 0
    local i = 1
    local n = #s
    local wraps = true
    while i <= n do
      local ch = s:sub(i, i)
      if ch == "\\" then
        i = i + 2
      else
        if ch == "{" then
          depth = depth + 1
        elseif ch == "}" then
          depth = depth - 1
          if depth == 0 and i < n then
            wraps = false
            break
          end
        end
        i = i + 1
      end
    end
    if wraps and depth == 0 then
      return s:sub(2, -2)
    end
  end
  return s
end

-- Parse LaTeX key=value list respecting nested braces and escaped \{ \}
function M.parse_keyval(raw)
  local result = {}
  if not raw or raw == "" then
    return result
  end

  local entries = {}
  local buf = {}
  local depth = 0
  local i = 1
  local n = #raw
  while i <= n do
    local ch = raw:sub(i, i)
    if ch == "\\" and i < n then
      buf[#buf + 1] = raw:sub(i, i + 1)
      i = i + 2
    elseif ch == "%" then
      -- Skip inline comment inside multiline keyval block
      local nl = raw:find("\n", i, true)
      if nl then
        i = nl + 1
      else
        break
      end
    elseif ch == "{" then
      depth = depth + 1
      buf[#buf + 1] = ch
      i = i + 1
    elseif ch == "}" then
      if depth > 0 then
        depth = depth - 1
      end
      buf[#buf + 1] = ch
      i = i + 1
    elseif ch == "," and depth == 0 then
      entries[#entries + 1] = table.concat(buf)
      buf = {}
      i = i + 1
    else
      buf[#buf + 1] = ch
      i = i + 1
    end
  end
  if #buf > 0 then
    entries[#entries + 1] = table.concat(buf)
  end

  for _, item in ipairs(entries) do
    local t = trim(item)
    if t ~= "" then
      local eq = t:find("=", 1, true)
      if eq then
        local k = trim(t:sub(1, eq - 1))
        local v = strip_outer_braces(t:sub(eq + 1))
        if k ~= "" then
          result[k] = v
        end
      else
        result[t] = true
      end
    end
  end
  return result
end

-- Skip horizontal whitespace and TeX comments
local function skip_ws_and_comments(text, pos)
  local n = #text
  while pos <= n do
    local ch = text:sub(pos, pos)
    if ch == " " or ch == "\t" or ch == "\r" or ch == "\n" then
      pos = pos + 1
    elseif ch == "%" and not is_escaped(text, pos) then
      local nl = text:find("\n", pos, true)
      if nl then
        pos = nl + 1
      else
        return n + 1
      end
    else
      break
    end
  end
  return pos
end

-- Scan balanced {...} starting at text[pos] == '{'
local function scan_braced(text, pos)
  local n = #text
  if pos > n or text:sub(pos, pos) ~= "{" then
    return nil, pos
  end
  local depth = 1
  local i = pos + 1
  while i <= n and depth > 0 do
    local ch = text:sub(i, i)
    if ch == "\\" and i < n then
      i = i + 2
    elseif ch == "%" and not is_escaped(text, i) then
      local nl = text:find("\n", i, true)
      if nl then
        i = nl + 1
      else
        i = n + 1
      end
    elseif ch == "{" then
      depth = depth + 1
      i = i + 1
    elseif ch == "}" then
      depth = depth - 1
      i = i + 1
    else
      i = i + 1
    end
  end
  if depth == 0 then
    return text:sub(pos + 1, i - 2), i
  end
  return text:sub(pos + 1), n + 1
end

-- Scan balanced [...] starting at text[pos] == '[', respecting nested {...}
local function scan_bracketed(text, pos)
  local n = #text
  if pos > n or text:sub(pos, pos) ~= "[" then
    return nil, pos
  end
  local brace_depth = 0
  local i = pos + 1
  while i <= n do
    local ch = text:sub(i, i)
    if ch == "\\" and i < n then
      i = i + 2
    elseif ch == "%" and not is_escaped(text, i) then
      local nl = text:find("\n", i, true)
      if nl then
        i = nl + 1
      else
        i = n + 1
      end
    elseif ch == "{" then
      brace_depth = brace_depth + 1
      i = i + 1
    elseif ch == "}" then
      if brace_depth > 0 then
        brace_depth = brace_depth - 1
      end
      i = i + 1
    elseif ch == "]" and brace_depth == 0 then
      return text:sub(pos + 1, i - 1), i + 1
    else
      i = i + 1
    end
  end
  return text:sub(pos + 1), n + 1
end

local function parse_rule_list(raw)
  local set = {}
  for token in raw:gmatch("[^,%s]+") do
    set[token] = true
  end
  return set
end

local function parse_pragmas(lines)
  local pragmas = {
    disable_line = {},
    ranges = {},
    tex_program = nil,
  }
  local active_ranges = {}
  local pending_next_line = nil

  for idx, line in ipairs(lines) do
    -- Detect % !TeX program = ...
    local prog = line:match("^%s*%%%s*![Tt][Ee][Xx]%s+[Pp][Rr][Oo][Gg][Rr][Aa][Mm]%s*=%s*([%w_%-]+)")
    if prog and not pragmas.tex_program then
      pragmas.tex_program = prog:lower()
    end

    -- Find first unescaped %
    local comment_pos = nil
    local i = 1
    local len = #line
    while i <= len do
      if line:sub(i, i) == "%" and not is_escaped(line, i) then
        comment_pos = i
        break
      end
      i = i + 1
    end

    local code_part = comment_pos and trim(line:sub(1, comment_pos - 1)) or trim(line)
    local comment_part = comment_pos and trim(line:sub(comment_pos + 1)) or nil

    -- Apply pending disable-next-line on the first non-blank, non-comment-only line
    if pending_next_line and code_part ~= "" then
      pragmas.disable_line[idx] = pragmas.disable_line[idx] or {}
      for r in pairs(pending_next_line) do
        pragmas.disable_line[idx][r] = true
      end
      pending_next_line = nil
    end

    if comment_part then
      local next_rules = comment_part:match("^ltxua:%s*disable%-next%-line%s*=%s*(.+)$")
      local dis_rules = comment_part:match("^ltxua:%s*disable%s*=%s*(.+)$")
      local en_rules = comment_part:match("^ltxua:%s*enable%s*=%s*(.+)$")

      if next_rules then
        pending_next_line = pending_next_line or {}
        for r in pairs(parse_rule_list(next_rules)) do
          pending_next_line[r] = true
        end
      elseif dis_rules then
        local rset = parse_rule_list(dis_rules)
        if code_part ~= "" then
          pragmas.disable_line[idx] = pragmas.disable_line[idx] or {}
          for r in pairs(rset) do
            pragmas.disable_line[idx][r] = true
          end
        else
          active_ranges[#active_ranges + 1] = {
            start_line = idx,
            end_line = #lines,
            rules = rset,
          }
        end
      elseif en_rules then
        local eset = parse_rule_list(en_rules)
        for _, rng in ipairs(active_ranges) do
          if rng.end_line == #lines then
            if eset["all"] then
              rng.end_line = idx
            else
              for r in pairs(eset) do
                if rng.rules[r] then
                  rng.end_line = idx
                end
              end
            end
          end
        end
      end
    end
  end

  pragmas.ranges = active_ranges
  return pragmas
end

local function copy_env_stack(stack)
  local out = {}
  for i = 1, #stack do
    out[i] = {
      name = stack[i].name,
      line = stack[i].line,
      col = stack[i].col,
    }
  end
  return out
end

local function has_group_tag(group_stack, target_tag)
  for i = #group_stack, 1, -1 do
    if group_stack[i] == target_tag then
      return true
    end
  end
  return false
end

local function has_env(env_stack, target_name)
  for i = #env_stack, 1, -1 do
    if env_stack[i].name == target_name then
      return true
    end
  end
  return false
end

function M.tokenize(text, filename, config)
  local lines = split_lines(text)
  local offsets = build_line_offsets(text)
  local pragmas = parse_pragmas(lines)
  local custom_graphics = (config and config.custom_graphics) or {}

  local doc = {
    filename = filename or "<memory>",
    lines = lines,
    pragmas = pragmas,
    commands = {},
    environments = {},
    dollar_display_math = {},
    has_math = false,
    pseudo_headings = {},
  }

  local env_stack = {}
  local group_stack = {}
  local pending_group_tag = nil
  local in_expl3 = false

  local pos = 1
  local n = #text

  -- Detect standalone visual pseudo-headings on non-verbatim lines after tokenization helper
  local skip_lines = {}

  while pos <= n do
    local ch = text:sub(pos, pos)

    -- Comment
    if ch == "%" and not is_escaped(text, pos) then
      local nl = text:find("\n", pos, true)
      pos = nl and (nl + 1) or (n + 1)

    -- Braces tracking container tags
    elseif ch == "{" then
      group_stack[#group_stack + 1] = pending_group_tag or "group"
      pending_group_tag = nil
      pos = pos + 1

    elseif ch == "}" then
      if #group_stack > 0 then
        group_stack[#group_stack] = nil
      end
      pending_group_tag = nil
      pos = pos + 1

    -- Dollar math ($ or $$)
    elseif ch == "$" and not is_escaped(text, pos) then
      if in_expl3 then
        pos = pos + 1
      elseif text:sub(pos, pos + 1) == "$$" then
        local line, col = offset_to_line_col(offsets, pos)
        doc.dollar_display_math[#doc.dollar_display_math + 1] = {
          file = doc.filename,
          line = line,
          col = col,
        }
        doc.has_math = true
        -- Advance past closing $$
        local close_pos = text:find("$$", pos + 2, true)
        if close_pos then
          pos = close_pos + 2
        else
          pos = pos + 2
        end
      else
        doc.has_math = true
        -- Advance past closing single $
        local i = pos + 1
        while i <= n do
          local c = text:sub(i, i)
          if c == "\\" and i < n then
            i = i + 2
          elseif c == "%" and not is_escaped(text, i) then
            local nl = text:find("\n", i, true)
            i = nl and (nl + 1) or (n + 1)
          elseif c == "$" then
            i = i + 1
            break
          else
            i = i + 1
          end
        end
        pos = i
      end

    -- Backslash command
    elseif ch == "\\" then
      pending_group_tag = nil
      local cmd_start = pos
      local line, col = offset_to_line_col(offsets, cmd_start)
      local next_ch = text:sub(pos + 1, pos + 1)

      if next_ch == "[" or next_ch == "(" then
        if not in_expl3 then
          doc.has_math = true
        end
        pos = pos + 2
      elseif next_ch == "]" or next_ch == ")" then
        pos = pos + 2
      elseif next_ch:match("[A-Za-z@]") then
        local _, name_end, name = text:find("^\\([A-Za-z@]+%*?)", pos)
        pos = name_end + 1

        if name == "ExplSyntaxOn" then
          in_expl3 = true
          skip_lines[line] = true
        elseif name == "ExplSyntaxOff" then
          in_expl3 = false
          skip_lines[line] = true
        elseif in_expl3 then
          skip_lines[line] = true
        elseif name == "verb" or name == "verb*" then
          local delim = text:sub(pos, pos)
          if delim ~= "" and delim ~= "\n" then
            local close_pos = text:find(delim, pos + 1, true)
            pos = close_pos and (close_pos + 1) or (pos + 1)
          end
        elseif name == "lstinline" or name == "mintinline" then
          local p = skip_ws_and_comments(text, pos)
          if text:sub(p, p) == "[" then
            local _, np = scan_bracketed(text, p)
            p = skip_ws_and_comments(text, np)
          end
          if name == "mintinline" and text:sub(p, p) == "{" then
            local _, np = scan_braced(text, p)
            p = skip_ws_and_comments(text, np)
          end
          local delim = text:sub(p, p)
          if delim == "{" then
            local _, np = scan_braced(text, p)
            pos = np
          elseif delim ~= "" and delim ~= "\n" then
            local close_pos = text:find(delim, p + 1, true)
            pos = close_pos and (close_pos + 1) or (p + 1)
          else
            pos = p
          end
        elseif name == "begin" then
          local p = skip_ws_and_comments(text, pos)
          local env_name, np = scan_braced(text, p)
          if env_name then
            env_name = trim(env_name)
            pos = np
            if VERBATIM_ENVS[env_name] then
              local end_pat = "\\end{" .. env_name .. "}"
              local end_pos = text:find(end_pat, pos, true)
              local end_line = #lines
              if end_pos then
                end_line = offset_to_line_col(offsets, end_pos)
                pos = end_pos + #end_pat
              else
                pos = n + 1
              end
              for ln = line, end_line do
                skip_lines[ln] = true
              end
            else
              -- Parse optional [...] and up to 2 mandatory {...} args on \begin{env}
              local opt_args = {}
              local mand_args = {}
              local ap = skip_ws_and_comments(text, pos)
              if text:sub(ap, ap) == "[" then
                local ov, ap2 = scan_bracketed(text, ap)
                if ov then
                  opt_args[#opt_args + 1] = ov
                  ap = ap2
                end
              end
              if env_name == "tabular" or env_name == "tabular*" or env_name == "tabularx"
                 or env_name == "longtable" or env_name == "tabulary" then
                local max_m = (env_name == "tabular*" or env_name == "tabularx" or env_name == "tabulary") and 2 or 1
                for _ = 1, max_m do
                  local mp = skip_ws_and_comments(text, ap)
                  if text:sub(mp, mp) == "{" then
                    local mv, mp2 = scan_braced(text, mp)
                    mand_args[#mand_args + 1] = mv
                    ap = mp2
                  else
                    break
                  end
                end
              end
              pos = ap

              if MATH_ENVS[env_name] then
                doc.has_math = true
              end

              local parent_names = {}
              for i = 1, #env_stack do
                parent_names[i] = env_stack[i].name
              end
              local env_rec = {
                file = doc.filename,
                name = env_name,
                line = line,
                col = col,
                end_line = #lines,
                end_col = 1,
                opt_args = opt_args,
                args = mand_args,
                parent_envs = parent_names,
                in_author_or_title = has_group_tag(group_stack, "author")
                  or has_group_tag(group_stack, "title")
                  or has_env(env_stack, "titlepage"),
              }
              env_stack[#env_stack + 1] = env_rec
              doc.environments[#doc.environments + 1] = env_rec
            end
          end
        elseif name == "end" then
          local p = skip_ws_and_comments(text, pos)
          local env_name, np = scan_braced(text, p)
          if env_name then
            env_name = trim(env_name)
            pos = np
            for i = #env_stack, 1, -1 do
              if env_stack[i].name == env_name then
                env_stack[i].end_line = line
                env_stack[i].end_col = col
                table.remove(env_stack, i)
                break
              end
            end
          end
        else
          local custom_spec = custom_graphics[name]
          local opaque_spec = OPAQUE_COMMANDS[name]
          local container_spec = CONTAINER_COMMANDS[name]

          local opt_args = {}
          local mand_args = {}
          local scan_pos = pos

          if not ZERO_ARG_COMMANDS[name] then
            local max_opt = 1
            local max_mand = 0
            if custom_spec then
              max_opt = 1
              max_mand = math.max(custom_spec.alt_arg or 1, custom_spec.path_arg or 1, 2)
            elseif opaque_spec then
              max_opt = opaque_spec.opt
              max_mand = opaque_spec.mand
            elseif container_spec then
              max_opt = container_spec.opt
              max_mand = container_spec.mand
            else
              max_opt = 1
              max_mand = 1
            end

            for _ = 1, max_opt do
              local p = skip_ws_and_comments(text, scan_pos)
              if text:sub(p, p) == "[" then
                local ov, np = scan_bracketed(text, p)
                opt_args[#opt_args + 1] = ov
                scan_pos = np
              else
                break
              end
            end

            for _ = 1, max_mand do
              local p = skip_ws_and_comments(text, scan_pos)
              if text:sub(p, p) == "{" then
                local mv, np = scan_braced(text, p)
                mand_args[#mand_args + 1] = mv
                scan_pos = np
              else
                break
              end
            end
          end

          local end_line = offset_to_line_col(offsets, math.max(cmd_start, scan_pos - 1))
          doc.commands[#doc.commands + 1] = {
            file = doc.filename,
            name = name,
            line = line,
            col = col,
            end_line = end_line,
            opt_args = opt_args,
            args = mand_args,
            env_stack = copy_env_stack(env_stack),
            in_author_or_title = has_group_tag(group_stack, "author")
              or has_group_tag(group_stack, "title")
              or has_env(env_stack, "titlepage"),
            in_semantic_emphasis = has_group_tag(group_stack, "emphasis")
              or has_group_tag(group_stack, "heading")
              or has_group_tag(group_stack, "caption"),
            raw_line = lines[line] or "",
          }

          if opaque_spec or custom_spec then
            pos = scan_pos
          elseif container_spec then
            -- Skip optional arg only, let main loop scan inside mandatory {...}
            local p = skip_ws_and_comments(text, pos)
            if container_spec.opt > 0 and text:sub(p, p) == "[" then
              local _, np = scan_bracketed(text, p)
              pos = np
            end
            pending_group_tag = container_spec.tag
          end
        end
      else
        -- Escaped punctuation like \%, \{, \}, \$, \\
        pos = pos + 2
      end
    else
      if in_expl3 then
        local ln = offset_to_line_col(offsets, pos)
        skip_lines[ln] = true
      end
      pos = pos + 1
    end
  end

  -- Scan non-skipped lines for standalone visual pseudo-headings (UA-STR-005)
  for idx, raw in ipairs(lines) do
    if not skip_lines[idx] then
      local stripped = raw:gsub("([^\\])%%.*$", "%1"):gsub("^%%.*$", "")
      local t = trim(stripped)
      if t:match("^\\noindent") and not t:match("\\section") and not t:match("\\subsection")
         and not t:match("\\chapter") and not t:match("\\paragraph") then
        local has_bold = t:match("\\textbf") or t:match("\\bfseries")
        local has_size = t:match("\\[Ll]arge") or t:match("\\LARGE") or t:match("\\[Hh]uge")
        if has_bold and has_size then
          local col = (raw:find("\\noindent", 1, true) or 1)
          doc.pseudo_headings[#doc.pseudo_headings + 1] = {
            file = doc.filename,
            line = idx,
            col = col,
            text = t,
          }
        end
      end
    end
  end

  return doc
end

return M
