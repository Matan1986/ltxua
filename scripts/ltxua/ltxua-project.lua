-- ltxua-project.lua — Cycle-safe multi-file LaTeX project resolver (\input, \include, \subfile, \import)
-- Copyright (c) 2026 Matan1986
-- License: MIT

local lexer = require("ltxua-lexer")

local ok_lfs, lfs = pcall(require, "lfs")

local M = {}

local function normalize_path(p)
  local norm = p:gsub("\\", "/"):gsub("/+", "/")
  -- Resolve simple ./ and dir/../ segments
  local parts = {}
  local is_abs = norm:sub(1, 1) == "/"
  local drive = norm:match("^([A-Za-z]:)/")
  local rest = norm
  if drive then
    rest = norm:sub(4)
  elseif is_abs then
    rest = norm:sub(2)
  end

  for seg in rest:gmatch("[^/]+") do
    if seg == "." then
      -- skip
    elseif seg == ".." and #parts > 0 and parts[#parts] ~= ".." then
      parts[#parts] = nil
    else
      parts[#parts + 1] = seg
    end
  end

  local joined = table.concat(parts, "/")
  if drive then
    return drive .. "/" .. joined
  elseif is_abs then
    return "/" .. joined
  end
  return joined
end

local function dirname(p)
  local norm = normalize_path(p)
  local dir = norm:match("^(.*)/[^/]+$")
  return dir or "."
end

local function join_path(a, b)
  if not a or a == "" or a == "." then
    return normalize_path(b)
  end
  if b:sub(1, 1) == "/" or b:match("^[A-Za-z]:[/\\]") then
    return normalize_path(b)
  end
  return normalize_path(a .. "/" .. b)
end

local function file_exists(path)
  local fh = io.open(path, "r")
  if fh then
    fh:close()
    return true
  end
  return false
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

local function resolve_tex_target(root_dir, cur_dir, target, sub_dir)
  if not target or target == "" then
    return nil
  end
  target = target:gsub("^%s+", ""):gsub("%s+$", "")
  if target == "" then
    return nil
  end

  local candidates = {}
  local with_ext = target:match("%.[A-Za-z0-9]+$") and { target } or { target .. ".tex", target }

  if sub_dir and sub_dir ~= "" then
    for _, t in ipairs(with_ext) do
      candidates[#candidates + 1] = join_path(join_path(cur_dir, sub_dir), t)
      candidates[#candidates + 1] = join_path(join_path(root_dir, sub_dir), t)
    end
  end

  for _, t in ipairs(with_ext) do
    candidates[#candidates + 1] = join_path(root_dir, t)
    candidates[#candidates + 1] = join_path(cur_dir, t)
  end

  for _, c in ipairs(candidates) do
    if file_exists(c) then
      return normalize_path(c)
    end
  end

  -- Optional kpse fallback in live texlua
  if kpse and type(kpse.find_file) == "function" then
    local found = kpse.find_file(target, "tex")
    if found and file_exists(found) then
      return normalize_path(found)
    end
  end

  return nil
end

-- Load and flatten multi-file project in exact document traversal order (cycle-safe)
function M.load_project(root_path, config)
  local root_norm = normalize_path(root_path)
  if not file_exists(root_norm) then
    return nil, "File not found: " .. tostring(root_path)
  end

  local root_dir = dirname(root_norm)
  local project = {
    root = root_norm,
    root_dir = root_dir,
    files = {},
    docs_by_file = {},
    commands = {},
    environments = {},
    dollar_display_math = {},
    pseudo_headings = {},
    has_math = false,
    tex_program = nil,
    missing_includes = {},
    has_lfs = ok_lfs and (type(lfs) == "table"),
  }

  local active_stack = {}
  local visited = {}

  local function visit(filepath)
    local norm = normalize_path(filepath)
    if active_stack[norm] or visited[norm] then
      return
    end
    active_stack[norm] = true
    visited[norm] = true

    local content, err = read_file(norm)
    if not content then
      active_stack[norm] = nil
      return
    end

    local doc = lexer.tokenize(content, norm, config)
    project.files[#project.files + 1] = norm
    project.docs_by_file[norm] = doc
    if doc.has_math then
      project.has_math = true
    end
    if doc.pragmas.tex_program and not project.tex_program then
      project.tex_program = doc.pragmas.tex_program
    end

    for _, dm in ipairs(doc.dollar_display_math) do
      project.dollar_display_math[#project.dollar_display_math + 1] = dm
    end
    for _, ph in ipairs(doc.pseudo_headings) do
      project.pseudo_headings[#project.pseudo_headings + 1] = ph
    end
    for _, env in ipairs(doc.environments) do
      project.environments[#project.environments + 1] = env
    end

    local cur_dir = dirname(norm)
    for _, cmd in ipairs(doc.commands) do
      project.commands[#project.commands + 1] = cmd

      if cmd.name == "input" or cmd.name == "include" or cmd.name == "subfile" then
        local arg = cmd.args[1]
        if arg and arg ~= "" then
          local resolved = resolve_tex_target(root_dir, cur_dir, arg, nil)
          if resolved then
            visit(resolved)
          else
            project.missing_includes[#project.missing_includes + 1] = {
              file = norm,
              line = cmd.line,
              target = arg,
            }
          end
        end
      elseif cmd.name == "import" or cmd.name == "subimport" then
        local dir_arg = cmd.args[1]
        local file_arg = cmd.args[2]
        if file_arg and file_arg ~= "" then
          local resolved = resolve_tex_target(root_dir, cur_dir, file_arg, dir_arg)
          if resolved then
            visit(resolved)
          else
            project.missing_includes[#project.missing_includes + 1] = {
              file = norm,
              line = cmd.line,
              target = (dir_arg or "") .. file_arg,
            }
          end
        end
      end
    end

    active_stack[norm] = nil
  end

  visit(root_norm)
  return project, nil
end

return M
