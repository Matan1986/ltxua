-- ltxua-report.lua — human, porcelain, json, and SARIF 2.1.0 diagnostic formatters
-- Copyright (c) 2026 Matan1986
-- License: MIT

local M = {}

local function json_escape(s)
  local map = {
    ['"'] = '\\"',
    ['\\'] = '\\\\',
    ['\b'] = '\\b',
    ['\f'] = '\\f',
    ['\n'] = '\\n',
    ['\r'] = '\\r',
    ['\t'] = '\\t',
  }
  return '"' .. tostring(s):gsub('[%z\1-\31"\\]', function(c)
    if map[c] then
      return map[c]
    end
    return string.format("\\u%04x", string.byte(c))
  end) .. '"'
end

local function is_array(t)
  if type(t) ~= "table" then
    return false
  end
  local count = 0
  for k in pairs(t) do
    if type(k) ~= "number" or k < 1 or math.floor(k) ~= k then
      return false
    end
    count = count + 1
  end
  return count == #t
end

local function encode_json(val, indent, depth)
  indent = indent or 2
  depth = depth or 0
  local t = type(val)
  if val == nil then
    return "null"
  elseif t == "boolean" then
    return val and "true" or "false"
  elseif t == "number" then
    return tostring(val)
  elseif t == "string" then
    return json_escape(val)
  elseif t == "table" then
    local pad = string.rep(" ", depth * indent)
    local next_pad = string.rep(" ", (depth + 1) * indent)
    if is_array(val) then
      if #val == 0 then
        return "[]"
      end
      local items = {}
      for i = 1, #val do
        items[i] = next_pad .. encode_json(val[i], indent, depth + 1)
      end
      return "[\n" .. table.concat(items, ",\n") .. "\n" .. pad .. "]"
    else
      local keys = {}
      for k in pairs(val) do
        keys[#keys + 1] = tostring(k)
      end
      table.sort(keys)
      if #keys == 0 then
        return "{}"
      end
      local items = {}
      for i = 1, #keys do
        local k = keys[i]
        items[i] = next_pad .. json_escape(k) .. ": " .. encode_json(val[k], indent, depth + 1)
      end
      return "{\n" .. table.concat(items, ",\n") .. "\n" .. pad .. "}"
    end
  end
  return "null"
end

M.encode_json = encode_json

function M.summarize(diags)
  local s = { errors = 0, warnings = 0, info = 0, total = #diags }
  for _, d in ipairs(diags) do
    if d.severity == "error" then
      s.errors = s.errors + 1
    elseif d.severity == "warning" then
      s.warnings = s.warnings + 1
    else
      s.info = s.info + 1
    end
  end
  return s
end

local function normalize_uri(path)
  return tostring(path or ""):gsub("\\", "/")
end

function M.format_human(diags)
  local lines = {}
  for _, d in ipairs(diags) do
    local conf_str = (d.source == "post" and d.confidence)
      and (" [confidence=" .. d.confidence .. "]") or ""
    lines[#lines + 1] = string.format(
      "%s:%d:%d: %s [%s]: %s (%s)%s. Fix: %s",
      normalize_uri(d.file),
      d.line or 1,
      d.col or 1,
      d.severity,
      d.rule_id,
      d.message,
      d.reference or "",
      conf_str,
      d.hint or ""
    )
  end
  local s = M.summarize(diags)
  lines[#lines + 1] = string.format(
    "Summary: %d error(s), %d warning(s), %d info (%d total).",
    s.errors, s.warnings, s.info, s.total
  )
  return table.concat(lines, "\n") .. "\n"
end

function M.format_porcelain(diags)
  local lines = {}
  for _, d in ipairs(diags) do
    local msg = tostring(d.message or ""):gsub("[\r\n]+", " ")
    lines[#lines + 1] = string.format(
      "%s:%d:%d:%s:%s:%s:%s",
      normalize_uri(d.file),
      d.line or 1,
      d.col or 1,
      d.severity,
      d.rule_id,
      d.confidence or "exact",
      msg
    )
  end
  return table.concat(lines, "\n") .. (#lines > 0 and "\n" or "")
end

function M.format_json(diags, meta)
  local payload = {
    tool = "ltxua",
    version = meta.version or "0.1.0",
    mode = meta.mode or "check",
    root = normalize_uri(meta.root or ""),
    summary = M.summarize(diags),
    diagnostics = {},
  }
  for i, d in ipairs(diags) do
    payload.diagnostics[i] = {
      rule_id = d.rule_id,
      family = d.family,
      severity = d.severity,
      file = normalize_uri(d.file),
      line = d.line or 1,
      col = d.col or 1,
      message = d.message,
      reference = d.reference,
      hint = d.hint,
      confidence = d.confidence or "exact",
      source = d.source or "static",
    }
  end
  return encode_json(payload, 2, 0) .. "\n"
end

local function sarif_level(sev)
  if sev == "error" then
    return "error"
  elseif sev == "warning" then
    return "warning"
  end
  return "note"
end

function M.format_sarif(diags, meta, rule_catalog)
  local rules_arr = {}
  local seen_ids = {}

  -- Include all catalog rules in deterministic sorted order
  local ids = {}
  if type(rule_catalog) == "table" then
    for id in pairs(rule_catalog) do
      ids[#ids + 1] = id
    end
  end
  for _, d in ipairs(diags) do
    if not seen_ids[d.rule_id] and (not rule_catalog or not rule_catalog[d.rule_id]) then
      ids[#ids + 1] = d.rule_id
    end
    seen_ids[d.rule_id] = true
  end
  table.sort(ids)

  for _, id in ipairs(ids) do
    local r = rule_catalog and rule_catalog[id] or nil
    rules_arr[#rules_arr + 1] = {
      id = id,
      name = r and r.title or id,
      shortDescription = { text = r and r.title or id },
      help = { text = r and r.hint or "" },
      defaultConfiguration = {
        level = sarif_level(r and r.severity or "warning"),
      },
      properties = {
        family = r and r.family or "GENERAL",
        reference = r and r.reference or "",
      },
    }
  end

  local results_arr = {}
  for i, d in ipairs(diags) do
    results_arr[i] = {
      ruleId = d.rule_id,
      level = sarif_level(d.severity),
      message = { text = d.message .. " Fix: " .. tostring(d.hint or "") },
      locations = {
        {
          physicalLocation = {
            artifactLocation = { uri = normalize_uri(d.file) },
            region = {
              startLine = math.max(1, d.line or 1),
              startColumn = math.max(1, d.col or 1),
            },
          },
        },
      },
      properties = {
        confidence = d.confidence or "exact",
        reference = d.reference or "",
        fix = d.hint or "",
        source = d.source or "static",
      },
    }
  end

  local sarif = {
    ["$schema"] = "https://json.schemastore.org/sarif-2.1.0.json",
    version = "2.1.0",
    runs = {
      {
        tool = {
          driver = {
            name = "ltxua",
            version = meta.version or "0.1.0",
            informationUri = "https://github.com/Matan1986/ltxua",
            rules = rules_arr,
          },
        },
        results = results_arr,
      },
    },
  }

  return encode_json(sarif, 2, 0) .. "\n"
end

function M.render(format_name, diags, meta, rule_catalog)
  if format_name == "porcelain" then
    return M.format_porcelain(diags)
  elseif format_name == "json" then
    return M.format_json(diags, meta)
  elseif format_name == "sarif" then
    return M.format_sarif(diags, meta, rule_catalog)
  end
  return M.format_human(diags)
end

return M
