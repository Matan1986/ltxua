"""test_lua_sanity.py — Pure-Python static integrity auditor for scripts/ltxua/*.lua.

This suite statically audits Lua 5.3 syntax hygiene, balanced block keywords, balanced
delimiters, acyclic module require graph, and 1-to-1 36-rule parity with the Python reference.
"""

from __future__ import annotations

import os
import re
import unittest

from ref_python.ltxua_ref import post as py_post, rules_static as py_static

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
LUA_DIR = os.path.join(REPO_ROOT, "scripts", "ltxua")


def _tokenize_lua(code: str) -> list[tuple[str, str, int]]:
    """Strip comments and string literals, emitting (kind, value, line) tokens."""
    tokens: list[tuple[str, str, int]] = []
    i = 0
    n = len(code)
    line = 1

    # Skip optional shebang on line 1
    if code.startswith("#!"):
        nl = code.find("\n")
        if nl == -1:
            return tokens
        i = nl + 1
        line = 2

    def match_long_bracket(pos: int) -> int | None:
        if pos >= n or code[pos] != "[":
            return None
        j = pos + 1
        while j < n and code[j] == "=":
            j += 1
        if j < n and code[j] == "[":
            return j - pos - 1  # number of '='
        return None

    while i < n:
        ch = code[i]
        if ch == "\n":
            line += 1
            i += 1
        elif ch in " \t\r\f\v":
            i += 1
        # Comments (-- or --[=[...]=])
        elif code.startswith("--", i):
            eq_count = match_long_bracket(i + 2)
            if eq_count is not None:
                close_seq = "]" + ("=" * eq_count) + "]"
                end = code.find(close_seq, i + 4 + eq_count)
                if end == -1:
                    raise AssertionError(f"Unterminated Lua long comment at line {line}")
                line += code[i : end + len(close_seq)].count("\n")
                i = end + len(close_seq)
            else:
                nl = code.find("\n", i)
                i = nl if nl != -1 else n
        # Long strings [=[...]=]
        elif ch == "[" and match_long_bracket(i) is not None:
            eq_count = match_long_bracket(i)
            assert eq_count is not None
            close_seq = "]" + ("=" * eq_count) + "]"
            end = code.find(close_seq, i + 2 + eq_count)
            if end == -1:
                raise AssertionError(f"Unterminated Lua long string at line {line}")
            line += code[i : end + len(close_seq)].count("\n")
            tokens.append(("STRING", "", line))
            i = end + len(close_seq)
        # Quoted strings
        elif ch in ('"', "'"):
            quote = ch
            start_line = line
            i += 1
            while i < n:
                c = code[i]
                if c == "\\":
                    if i + 1 < n and code[i + 1] == "\n":
                        line += 1
                    i += 2
                elif c == quote:
                    i += 1
                    break
                elif c == "\n":
                    raise AssertionError(f"Unterminated Lua string literal at line {start_line}")
                else:
                    i += 1
            else:
                raise AssertionError(f"Unterminated Lua string literal at line {start_line}")
            tokens.append(("STRING", "", start_line))
        # Identifiers / keywords
        elif ch.isalpha() or ch == "_":
            j = i + 1
            while j < n and (code[j].isalnum() or code[j] == "_"):
                j += 1
            tokens.append(("WORD", code[i:j], line))
            i = j
        # Numbers
        elif ch.isdigit():
            j = i + 1
            while j < n and (code[j].isalnum() or code[j] in "._"):
                j += 1
            tokens.append(("NUM", code[i:j], line))
            i = j
        # Delimiters and punctuation
        elif ch in "()[]{}":
            tokens.append(("DELIM", ch, line))
            i += 1
        elif ch in ".:,;=+-*/%^#<>~":
            tokens.append(("OP", ch, line))
            i += 1
        else:
            i += 1

    return tokens


class TestLuaStaticIntegrity(unittest.TestCase):
    def setUp(self) -> None:
        self.lua_files = sorted(
            os.path.join(LUA_DIR, f) for f in os.listdir(LUA_DIR) if f.endswith(".lua")
        )
        self.assertEqual(len(self.lua_files), 8, "Expected 8 pure-Lua modules in scripts/ltxua/")

    def test_balanced_delimiters_all_lua_files(self) -> None:
        pairs = {"(": ")", "[": "]", "{": "}"}
        closers = {")", "]", "}"}
        all_files = self.lua_files + [os.path.join(REPO_ROOT, "build.lua")]
        for path in all_files:
            with self.subTest(file=os.path.basename(path)):
                with open(path, "r", encoding="utf-8") as fh:
                    code = fh.read()
                tokens = _tokenize_lua(code)
                stack: list[tuple[str, int]] = []
                for kind, val, ln in tokens:
                    if kind != "DELIM":
                        continue
                    if val in pairs:
                        stack.append((pairs[val], ln))
                    elif val in closers:
                        self.assertTrue(stack, f"Unmatched '{val}' at {os.path.basename(path)}:{ln}")
                        expected, open_ln = stack.pop()
                        self.assertEqual(
                            val,
                            expected,
                            f"Mismatched '{val}' at {os.path.basename(path)}:{ln} (opened at line {open_ln})",
                        )
                self.assertEqual(stack, [], f"Unclosed delimiters in {os.path.basename(path)}: {stack}")

    def test_balanced_block_keywords_all_lua_files(self) -> None:
        for path in self.lua_files:
            with self.subTest(file=os.path.basename(path)):
                with open(path, "r", encoding="utf-8") as fh:
                    code = fh.read()
                tokens = _tokenize_lua(code)
                block_stack: list[tuple[str, int]] = []
                expecting_loop_do = False

                for idx, (kind, val, ln) in enumerate(tokens):
                    if kind != "WORD":
                        continue
                    # Skip field/method accesses like tbl.end or tbl.function
                    prev_is_dot = idx > 0 and tokens[idx - 1][0] == "OP" and tokens[idx - 1][1] in (".", ":")
                    if prev_is_dot:
                        continue

                    if val == "function":
                        block_stack.append(("function", ln))
                    elif val == "if":
                        block_stack.append(("if", ln))
                    elif val in ("for", "while"):
                        block_stack.append((val, ln))
                        expecting_loop_do = True
                    elif val == "do":
                        if expecting_loop_do:
                            expecting_loop_do = False
                        else:
                            block_stack.append(("do", ln))
                    elif val == "repeat":
                        block_stack.append(("repeat", ln))
                    elif val == "until":
                        self.assertTrue(block_stack, f"Unexpected 'until' at {os.path.basename(path)}:{ln}")
                        top_kw, open_ln = block_stack.pop()
                        self.assertEqual(
                            top_kw,
                            "repeat",
                            f"'until' at line {ln} closed '{top_kw}' opened at line {open_ln}",
                        )
                    elif val == "end":
                        self.assertTrue(block_stack, f"Unexpected 'end' at {os.path.basename(path)}:{ln}")
                        top_kw, open_ln = block_stack.pop()
                        self.assertIn(
                            top_kw,
                            ("function", "if", "for", "while", "do"),
                            f"'end' at line {ln} closed '{top_kw}' opened at line {open_ln}",
                        )

                self.assertEqual(
                    block_stack,
                    [],
                    f"Unclosed Lua block keywords in {os.path.basename(path)}: {block_stack}",
                )

    def test_lua_require_graph_consistent_and_acyclic(self) -> None:
        graph: dict[str, list[str]] = {}
        available = {os.path.splitext(os.path.basename(p))[0] for p in self.lua_files}
        req_re = re.compile(r'require\(\s*"(ltxua-[a-z0-9-]+)"\s*\)')

        for path in self.lua_files:
            mod = os.path.splitext(os.path.basename(path))[0]
            with open(path, "r", encoding="utf-8") as fh:
                code = fh.read()
            deps = req_re.findall(code)
            for dep in deps:
                self.assertIn(dep, available, f"{mod}.lua requires missing module '{dep}'")
            graph[mod] = deps
            if mod != "ltxua":
                self.assertRegex(code, r"\breturn\s+M\s*$", f"Library module {mod}.lua should end with 'return M'")

        # Cycle detection via DFS
        visiting: set[str] = set()
        visited: set[str] = set()

        def dfs(node: str) -> None:
            self.assertNotIn(node, visiting, f"Circular require detected involving {node}")
            if node in visited:
                return
            visiting.add(node)
            for nxt in graph.get(node, []):
                dfs(nxt)
            visiting.remove(node)
            visited.add(node)

        for mod in graph:
            dfs(mod)

    def test_exact_36_rule_parity_between_lua_and_python(self) -> None:
        lua_static_path = os.path.join(LUA_DIR, "ltxua-rules-static.lua")
        lua_post_path = os.path.join(LUA_DIR, "ltxua-post.lua")

        rule_re = re.compile(
            r'\["(UA-[A-Z]+-\d{3})"\]\s*=\s*\{\s*id\s*=\s*"(UA-[A-Z]+-\d{3})"\s*,\s*family\s*=\s*"([A-Z]+)"\s*,\s*severity\s*=\s*"(error|warning|info)"'
        )

        def extract_lua_catalog(path: str) -> dict[str, tuple[str, str]]:
            with open(path, "r", encoding="utf-8") as fh:
                text = fh.read()
            out: dict[str, tuple[str, str]] = {}
            for m in rule_re.finditer(text):
                k_id, v_id, family, severity = m.groups()
                self.assertEqual(k_id, v_id)
                out[k_id] = (family, severity)
            return out

        lua_static = extract_lua_catalog(lua_static_path)
        lua_post = extract_lua_catalog(lua_post_path)

        py_static_map = {k: (v["family"], v["severity"]) for k, v in py_static.RULE_CATALOG.items()}
        py_post_map = {k: (v["family"], v["severity"]) for k, v in py_post.RULE_CATALOG.items()}

        self.assertEqual(len(lua_static), 31, "Expected 31 static rules in Lua")
        self.assertEqual(len(lua_post), 5, "Expected 5 post-compile rules in Lua")
        self.assertEqual(lua_static, py_static_map, "Static rule IDs/families/severities diverge between Lua and Python")
        self.assertEqual(lua_post, py_post_map, "Post rule IDs/families/severities diverge between Lua and Python")
        self.assertEqual(len(lua_static) + len(lua_post), 36)

    def test_verapdf_25_clause_parity_and_lua53_cleanliness(self) -> None:
        lua_post_path = os.path.join(LUA_DIR, "ltxua-post.lua")
        with open(lua_post_path, "r", encoding="utf-8") as fh:
            post_text = fh.read()
        lua_clauses = set(re.findall(r'\["(8\.[0-9.]+)"\]\s*=\s*\{\s*kind\s*=', post_text))
        py_clauses = set(py_post.VERAPDF_CLAUSE_MAP.keys())
        self.assertEqual(len(lua_clauses), 25)
        self.assertEqual(lua_clauses, py_clauses)

        # Ensure zero Lua 5.4-only variable attributes (<const>, <close>)
        for path in self.lua_files:
            with open(path, "r", encoding="utf-8") as fh:
                text = fh.read()
            self.assertNotRegex(text, r"<(?:const|close)>", f"Lua 5.4 attribute found in {os.path.basename(path)}")


if __name__ == "__main__":
    unittest.main()
