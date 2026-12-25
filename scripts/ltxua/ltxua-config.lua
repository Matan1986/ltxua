-- ltxua-config.lua — CLI argument parsing, safe .ltxuarc.lua loader, and inline pragma filtering
-- Copyright (c) 2026 Matan1986
-- License: MIT

local M = {}

M.VERSION = "0.1.0"

M.VALID_FORMATS = {
  human = true,
  porcelain = true,
  json = true,
  sarif = true,
}

M.VALID_SEVERITIES = {
  error = true,
  warning = true,
  info = true,
}

function M.default_config()
  return {
    custom_graphics = {},
    custom_tables = {},
    disabled_rules = {},
    severity_overrides = {},
    strict = false,
  }
end

local function trim(s)
  return (s:gsub("^%s+", ""):gsub("%s+$", ""))
end

local function list_to_set(tbl)
  local out = {}
  if type(tbl) ~= "table" then
    return out
  end
  for k, v in pairs(tbl) do
    if type(k) == "number" and type(v) == "string" then
      out[v] = true
    elseif type(k) == "string" and v then
      out[k] = true
    end
  end
  return out
end

function M.normalize_config(raw)
  local cfg = M.default_config()
  if type(raw) ~= "table" then
    return cfg
  end

  if type(raw.custom_graphics) == "table" then
    for macro, spec in pairs(raw.custom_graphics) do
      if type(macro) == "string" and type(spec) == "table" then
        local clean = macro:gsub("^\\", "")
        cfg.custom_graphics[clean] = {
          alt_arg = tonumber(spec.alt_arg),
          opt_alt = spec.opt_alt == true,
          path_arg = tonumber(spec.path_arg) or 1,
        }
      end
    end
  end

  if type(raw.custom_tables) == "table" then
    cfg.custom_tables = list_to_set(raw.custom_tables)
  end

  if type(raw.disabled_rules) == "table" then
    cfg.disabled_rules = list_to_set(raw.disabled_rules)
  end

  if type(raw.severity_overrides) == "table" then
    for rule_id, sev in pairs(raw.severity_overrides) do
      if type(rule_id) == "string" and type(sev) == "string" and M.VALID_SEVERITIES[sev] then
        cfg.severity_overrides[rule_id] = sev
      end
    end
  end

  if raw.strict == true then
    cfg.strict = true
  end

  return cfg
end

-- Safe sandboxed loader for .ltxuarc.lua (no os, io, debug, or global mutation)
function M.load_lua_config(filepath)
  local fh, err = io.open(filepath, "r")
  if not fh then
    return nil, "Cannot open config file: " .. tostring(err)
  end
  local content = fh:read("*a")
  fh:close()

  local env = {}
  local chunk, load_err = load(content, "@" .. filepath, "t", env)
  if not chunk then
    return nil, "Invalid Lua config syntax: " .. tostring(load_err)
  end

  local ok, result = pcall(chunk)
  if not ok then
    return nil, "Error executing Lua config: " .. tostring(result)
  end

  if type(result) == "table" then
    return M.normalize_config(result), nil
  end
  return M.normalize_config(env), nil
end

function M.load_config(filepath)
  if not filepath or filepath == "" then
    return M.default_config(), nil
  end
  return M.load_lua_config(filepath)
end

function M.discover_config(root_file)
  if not root_file or root_file == "" then
    return nil
  end
  local dir = root_file:match("^(.*)[/\\][^/\\]+$")
  local candidate = dir and (dir .. "/.ltxuarc.lua") or ".ltxuarc.lua"
  local fh = io.open(candidate, "r")
  if fh then
    fh:close()
    return candidate
  end
  return nil
end

-- Check whether a diagnostic is suppressed by config or inline pragmas
function M.is_suppressed(rule_id, line, pragmas, config)
  if config and config.disabled_rules then
    if config.disabled_rules[rule_id] or config.disabled_rules["all"] then
      return true
    end
  end

  if not pragmas then
    return false
  end

  if pragmas.disable_line and pragmas.disable_line[line] then
    local line_set = pragmas.disable_line[line]
    if line_set[rule_id] or line_set["all"] then
      return true
    end
  end

  if pragmas.ranges then
    for _, r in ipairs(pragmas.ranges) do
      if line >= r.start_line and line <= r.end_line then
        if r.rules[rule_id] or r.rules["all"] then
          return true
        end
      end
    end
  end

  return false
end

function M.effective_severity(rule_id, default_severity, config)
  if config and config.severity_overrides and config.severity_overrides[rule_id] then
    return config.severity_overrides[rule_id]
  end
  return default_severity
end

function M.parse_cli(args)
  local opts = {
    command = nil,
    target = nil,
    format = "human",
    config = nil,
    statusdb = nil,
    log = nil,
    tags = nil,
    verapdf = nil,
    strict = false,
    help = false,
    version = false,
  }

  local i = 1
  while i <= #args do
    local a = args[i]
    if a == "-h" or a == "--help" then
      opts.help = true
    elseif a == "-V" or a == "--version" then
      opts.version = true
    elseif a == "--strict" then
      opts.strict = true
    elseif a == "--porcelain" then
      opts.format = "porcelain"
    elseif a == "--json" then
      opts.format = "json"
    elseif a == "--sarif" then
      opts.format = "sarif"
    elseif a:match("^%-%-format=") then
      opts.format = trim(a:sub(10))
    elseif a == "--format" and i < #args then
      i = i + 1
      opts.format = trim(args[i])
    elseif a:match("^%-%-config=") then
      opts.config = trim(a:sub(10))
    elseif a == "--config" and i < #args then
      i = i + 1
      opts.config = trim(args[i])
    elseif a:match("^%-%-statusdb=") then
      opts.statusdb = trim(a:sub(12))
    elseif a == "--statusdb" and i < #args then
      i = i + 1
      opts.statusdb = trim(args[i])
    elseif a:match("^%-%-log=") then
      opts.log = trim(a:sub(7))
    elseif a == "--log" and i < #args then
      i = i + 1
      opts.log = trim(args[i])
    elseif a:match("^%-%-tags=") then
      opts.tags = trim(a:sub(8))
    elseif a == "--tags" and i < #args then
      i = i + 1
      opts.tags = trim(args[i])
    elseif a:match("^%-%-verapdf=") then
      opts.verapdf = trim(a:sub(11))
    elseif a == "--verapdf" and i < #args then
      i = i + 1
      opts.verapdf = trim(args[i])
    elseif a:sub(1, 1) == "-" then
      return nil, "Unknown option: " .. a
    else
      if not opts.command and (a == "check" or a == "audit") then
        opts.command = a
      elseif not opts.target then
        opts.target = a
      else
        return nil, "Unexpected positional argument: " .. a
      end
    end
    i = i + 1
  end

  if not M.VALID_FORMATS[opts.format] then
    return nil, "Invalid --format value: " .. tostring(opts.format)
  end

  return opts, nil
end

return M
