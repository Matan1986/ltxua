"""report.py — human, porcelain, json, and SARIF 2.1.0 diagnostic formatters."""

from __future__ import annotations

import json
from typing import Any


def summarize(diags: list[dict[str, Any]]) -> dict[str, int]:
    errors = sum(1 for d in diags if d["severity"] == "error")
    warnings = sum(1 for d in diags if d["severity"] == "warning")
    info = sum(1 for d in diags if d["severity"] not in ("error", "warning"))
    return {"errors": errors, "warnings": warnings, "info": info, "total": len(diags)}


def _normalize_uri(path: str) -> str:
    return str(path or "").replace("\\", "/")


def format_human(diags: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for d in diags:
        conf_str = f" [confidence={d['confidence']}]" if d.get("source") == "post" and d.get("confidence") else ""
        lines.append(
            f"{_normalize_uri(d['file'])}:{d.get('line', 1)}:{d.get('col', 1)}: "
            f"{d['severity']} [{d['rule_id']}]: {d['message']} ({d.get('reference', '')}){conf_str}. "
            f"Fix: {d.get('hint', '')}"
        )
    s = summarize(diags)
    lines.append(f"Summary: {s['errors']} error(s), {s['warnings']} warning(s), {s['info']} info ({s['total']} total).")
    return "\n".join(lines) + "\n"


def format_porcelain(diags: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for d in diags:
        msg = str(d.get("message") or "").replace("\r", " ").replace("\n", " ")
        lines.append(
            f"{_normalize_uri(d['file'])}:{d.get('line', 1)}:{d.get('col', 1)}:"
            f"{d['severity']}:{d['rule_id']}:{d.get('confidence', 'exact')}:{msg}"
        )
    return ("\n".join(lines) + "\n") if lines else ""


def format_json(diags: list[dict[str, Any]], meta: dict[str, Any]) -> str:
    payload = {
        "tool": "ltxua",
        "version": meta.get("version", "0.1.0"),
        "mode": meta.get("mode", "check"),
        "root": _normalize_uri(meta.get("root", "")),
        "summary": summarize(diags),
        "diagnostics": [
            {
                "rule_id": d["rule_id"],
                "family": d["family"],
                "severity": d["severity"],
                "file": _normalize_uri(d["file"]),
                "line": d.get("line", 1),
                "col": d.get("col", 1),
                "message": d["message"],
                "reference": d.get("reference", ""),
                "hint": d.get("hint", ""),
                "confidence": d.get("confidence", "exact"),
                "source": d.get("source", "static"),
            }
            for d in diags
        ],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def _sarif_level(sev: str) -> str:
    if sev == "error":
        return "error"
    if sev == "warning":
        return "warning"
    return "note"


def format_sarif(
    diags: list[dict[str, Any]],
    meta: dict[str, Any],
    rule_catalog: dict[str, dict[str, str]],
) -> str:
    ids = sorted(set(rule_catalog.keys()) | {d["rule_id"] for d in diags})
    rules_arr = []
    for rid in ids:
        r = rule_catalog.get(rid, {})
        rules_arr.append(
            {
                "id": rid,
                "name": r.get("title", rid),
                "shortDescription": {"text": r.get("title", rid)},
                "help": {"text": r.get("hint", "")},
                "defaultConfiguration": {"level": _sarif_level(r.get("severity", "warning"))},
                "properties": {
                    "family": r.get("family", "GENERAL"),
                    "reference": r.get("reference", ""),
                },
            }
        )

    results_arr = [
        {
            "ruleId": d["rule_id"],
            "level": _sarif_level(d["severity"]),
            "message": {"text": f"{d['message']} Fix: {d.get('hint', '')}"},
            "locations": [
                {
                    "physicalLocation": {
                        "artifactLocation": {"uri": _normalize_uri(d["file"])},
                        "region": {
                            "startLine": max(1, int(d.get("line", 1))),
                            "startColumn": max(1, int(d.get("col", 1))),
                        },
                    }
                }
            ],
            "properties": {
                "confidence": d.get("confidence", "exact"),
                "reference": d.get("reference", ""),
                "fix": d.get("hint", ""),
                "source": d.get("source", "static"),
            },
        }
        for d in diags
    ]

    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "ltxua",
                        "version": meta.get("version", "0.1.0"),
                        "informationUri": "https://github.com/Matan1986/ltxua",
                        "rules": rules_arr,
                    }
                },
                "results": results_arr,
            }
        ],
    }
    return json.dumps(sarif, indent=2, ensure_ascii=False) + "\n"


def render(
    format_name: str,
    diags: list[dict[str, Any]],
    meta: dict[str, Any],
    rule_catalog: dict[str, dict[str, str]],
) -> str:
    if format_name == "porcelain":
        return format_porcelain(diags)
    if format_name == "json":
        return format_json(diags, meta)
    if format_name == "sarif":
        return format_sarif(diags, meta, rule_catalog)
    return format_human(diags)
