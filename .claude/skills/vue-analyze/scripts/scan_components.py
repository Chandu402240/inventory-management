#!/usr/bin/env python3
"""Deterministic first pass over Vue SFCs: size metrics, risky patterns, and
cross-file duplicate helpers. Prints JSON. Stdlib only.

Usage: python scan_components.py [path ...]   (default: client/src)
The output is a map of where to look, not a verdict: the skill still reads the
flagged code before reporting anything.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

# Thresholds come from client/CLAUDE.md ("When to extract component").
TEMPLATE_MAX, SCRIPT_MAX = 100, 150

# Matches `const name = (...) =>`, `const name = async (...) =>` and `function name(`.
FUNC_RE = re.compile(
    r"^[ \t]*(?:const\s+(\w+)\s*=\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*=>|(?:async\s+)?function\s+(\w+)\s*\()",
    re.M)


def section(src, tag):
    m = re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}>", src, re.S)
    return m.group(1) if m else ""


def body_of(text, start):
    """Return the balanced {...} block (or single-line arrow body) starting at `start`."""
    brace = text.find("{", start)
    nl = text.find("\n", start)
    if brace == -1 or (nl != -1 and nl < brace and "=>" in text[start:nl] and "{" not in text[start:nl]):
        return text[start:nl if nl != -1 else len(text)]
    depth, i = 0, brace
    while i < len(text):
        depth += (text[i] == "{") - (text[i] == "}")
        i += 1
        if depth == 0:
            break
    return text[start:i]


def scan_file(path):
    src = path.read_text(encoding="utf-8")
    tpl, script, style = section(src, "template"), section(src, "script"), section(src, "style")
    lines = lambda s: len(s.strip().splitlines()) if s.strip() else 0
    info = {
        "file": str(path).replace("\\", "/"),
        "lines": {"template": lines(tpl), "script": lines(script), "style": lines(style)},
        "api_style": "script-setup" if "<script setup" in src else ("options+setup()" if "setup(" in script else ("options" if "export default" in script else "none")),
        "flags": [],
    }
    f = info["flags"]
    if info["lines"]["template"] > TEMPLATE_MAX:
        f.append(f"template {info['lines']['template']} lines (> {TEMPLATE_MAX}): extraction candidate")
    if info["lines"]["script"] > SCRIPT_MAX:
        f.append(f"script {info['lines']['script']} lines (> {SCRIPT_MAX}): extract composable/component")
    if re.search(r"^\s*(?:data\s*\(\)|methods\s*:|computed\s*:)", script, re.M) and "setup(" in script:
        f.append("mixes Options API sections with setup()")

    for m in re.finditer(r"v-for=\"([^\"]+)\"", tpl):
        line = tpl[:m.start()].count("\n") + 1
        tag_end = tpl.find(">", m.start())
        tag = tpl[m.start():tag_end]
        key = re.search(r":key=\"([^\"]+)\"", tag)
        idx = re.match(r"\(\s*\w+\s*,\s*(\w+)\s*\)", m.group(1))
        if not key and "<template" not in tpl[max(0, m.start() - 20):m.start()]:
            f.append(f"template line ~{line}: v-for without :key")
        elif key and idx and key.group(1).strip() == idx.group(1):
            f.append(f"template line ~{line}: v-for keyed by index")

    n_if, n_show = len(re.findall(r"\bv-if\b", tpl)), len(re.findall(r"\bv-show\b", tpl))
    info["counts"] = {"v-if": n_if, "v-show": n_show, "watch": len(re.findall(r"\bwatch(?:Effect)?\(", script)),
                      "computed": len(re.findall(r"\bcomputed\(", script)), "ref": len(re.findall(r"\b(?:ref|reactive)\(", script))}
    # Method calls inside {{ }} or bindings re-run every render; flag the ones that look like pure formatting.
    calls = set(re.findall(r"\{\{\s*(format\w+|get\w+|calc\w+)\(", tpl))
    if calls:
        f.append("template calls functions on every render: " + ", ".join(sorted(calls)) + " (cheap formatters are fine; flag only if they loop or filter)")
    if re.search(r"\.(filter|map|reduce|sort)\(", tpl):
        f.append("array transform inside template expression")
    if re.search(r"\.sort\(", script) and re.search(r"computed\(", script):
        f.append("check .sort() inside computed: sorts in place and mutates source array")
    if re.search(r"console\.log\(", script):
        f.append(f"{len(re.findall(r'console[.]log[(]', script))} console.log call(s)")
    if re.search(r"@\w*(input|resize|scroll)\b", tpl) and "debounce" not in script.lower():
        f.append("high-frequency event handler with no debounce")
    if re.search(r"^import\s+\w+\s+from\s+'\.\./components/", script, re.M) and "defineAsyncComponent" not in script:
        info["eager_component_imports"] = len(re.findall(r"^import\s+\w+\s+from\s+'\.\./components/", script, re.M))
    funcs = {}
    for m in FUNC_RE.finditer(script):
        name = m.group(1) or m.group(2)
        body = re.sub(r"\s+", "", body_of(script, m.end()))
        if len(body) > 40:
            funcs[name] = hashlib.md5(body.encode()).hexdigest()
    info["_funcs"] = funcs
    return info


def main():
    roots = [Path(a) for a in sys.argv[1:]] or [Path("client/src")]
    files = sorted(p for r in roots for p in ([r] if r.is_file() else r.rglob("*.vue")))
    results = [scan_file(p) for p in files]
    by_name, by_hash = {}, {}
    for r in results:
        for n, h in r["_funcs"].items():
            by_name.setdefault(n, []).append((r["file"], h))
            by_hash.setdefault(h, []).append((r["file"], n))
    dupes = {
        "identical_bodies": [{"functions": sorted({n for _, n in v}), "files": [f for f, _ in v]} for v in by_hash.values() if len({f for f, _ in v}) > 1],
        "same_name_different_body": [{"function": n, "files": [f for f, _ in v]} for n, v in by_name.items()
                                      if len({f for f, _ in v}) > 1 and len({h for _, h in v}) > 1],
    }
    for r in results:
        r.pop("_funcs")
    print(json.dumps({"files": results, "duplicates": dupes}, indent=2))


if __name__ == "__main__":
    main()
