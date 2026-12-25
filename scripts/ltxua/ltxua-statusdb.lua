-- ltxua-statusdb.lua — Live kpse reader + TSV/YAML-subset parser for latex-tagging-status
-- Copyright (c) 2026 Matan1986
-- License: MIT

local M = {}

M.VALID_STATUSES = {
  ["compatible"] = true,
  ["partially-compatible"] = true,
  ["currently-incompatible"] = true,
  ["no-support"] = true,
  ["unknown"] = true,
}

local function trim(s)
  return (s:gsub("^%s+", ""):gsub("%s+$", ""))
end

local function unquote(s)
  s = trim(s)
  if (s:sub(1, 1) == '"' and s:sub(-1, -1) == '"')
     or (s:sub(1, 1) == "'" and s:sub(-1, -1) == "'") then
    return s:sub(2, -2)
  end
  return s
end

-- Parse TSV format: name<TAB>kind<TAB>status<TAB>note
function M.parse_tsv(content)
  local db = {}
  for line in (content .. "\n"):gmatch("([^\r\n]*)\r?\n") do
    local t = trim(line)
    if t ~= "" and t:sub(1, 1) ~= "#" then
      local cols = {}
      for field in (line .. "\t"):gmatch("([^\t]*)\t") do
        cols[#cols + 1] = trim(field)
      end
      local name = cols[1]
      local kind = cols[2] or "package"
      local status = cols[3] or "unknown"
      local note = cols[4] or ""
      if #cols >= 3 and name and name ~= "" and name ~= "name" then
        if not M.VALID_STATUSES[status] then
          status = "unknown"
        end
        db[name] = {
          name = name,
          kind = kind,
          status = status,
          note = note,
        }
      end
    end
  end
  return db
end

-- Parse YAML subset used by latex-tagging-status entries:
-- pkgname:
--   kind: package
--   status: compatible
--   note: ...
function M.parse_yaml_subset(content)
  local db = {}
  local current = nil
  for line in (content .. "\n"):gmatch("([^\r\n]*)\r?\n") do
    if not line:match("^%s*#") and trim(line) ~= "" then
      local top_key = line:match("^([%w_%-%.]+):%s*$")
      if top_key then
        current = {
          name = top_key,
          kind = "package",
          status = "unknown",
          note = "",
        }
        db[top_key] = current
      elseif current then
        local k, v = line:match("^%s+([%w_%-]+):%s*(.*)$")
        if k and v then
          local val = unquote(v)
          if k == "status" then
            current.status = M.VALID_STATUSES[val] and val or "unknown"
          elseif k == "kind" or k == "type" then
            current.kind = val
          elseif k == "note" or k == "comment" then
            current.note = val
          end
        end
      end
    end
  end
  return db
end

function M.load_file(filepath)
  local fh, err = io.open(filepath, "r")
  if not fh then
    return nil, "Cannot open status DB: " .. tostring(err)
  end
  local content = fh:read("*a")
  fh:close()

  if filepath:match("%.ya?ml$") then
    return { entries = M.parse_yaml_subset(content), source = filepath }, nil
  end
  return { entries = M.parse_tsv(content), source = filepath }, nil
end

function M.discover_default(script_dir)
  -- 1. Prefer live TeX Live latex-tagging-status via kpse when running inside texlua
  if kpse and type(kpse.find_file) == "function" then
    local kpse_candidates = {
      "latex-tagging-status.yaml",
      "latex-tagging-status.tsv",
      "latex-tagging-status.txt",
    }
    for _, fname in ipairs(kpse_candidates) do
      local found = kpse.find_file(fname, "texmfscripts") or kpse.find_file(fname, "tex")
      if found then
        local db = M.load_file(found)
        if db and next(db.entries) ~= nil then
          return db
        end
      end
    end
  end

  -- 2. Fallback to offline prototype TSV fixture bundled with repository
  local fallbacks = {
    (script_dir and (script_dir .. "/../../data/latex-tagging-status-sample.tsv") or nil),
    (script_dir and (script_dir .. "/data/latex-tagging-status-sample.tsv") or nil),
    "data/latex-tagging-status-sample.tsv",
  }
  for _, path in ipairs(fallbacks) do
    if path then
      local db = M.load_file(path)
      if db then
        return db
      end
    end
  end

  return { entries = {}, source = "empty" }
end

function M.lookup(db, name)
  if not db or not db.entries then
    return nil
  end
  return db.entries[name]
end

return M
