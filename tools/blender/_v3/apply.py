#!/usr/bin/env python3
"""Splice v3 shape-pass functions into tools/blender/build_flexity.py."""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent
TARGET = ROOT.parent / "build_flexity.py"

FUNC_FILES = [
    ROOT / "funcs_a.py",
    ROOT / "funcs_b.py",
    ROOT / "funcs_c.py",
]


def split_funcs(text: str) -> dict[str, str]:
    text = text.lstrip()
    # drop leading comment block
    lines = text.splitlines(keepends=True)
    while lines and (lines[0].startswith("#") or lines[0].strip() == ""):
        lines.pop(0)
    text = "".join(lines)
    parts: dict[str, str] = {}
    matches = list(re.finditer(r"^def ([A-Za-z_][A-Za-z0-9_]*)\(", text, re.M))
    for i, m in enumerate(matches):
        name = m.group(1)
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        src = text[start:end].rstrip() + "\n"
        parts[name] = src
    return parts


def replace_func(src: str, name: str, new_src: str) -> str:
    pat = re.compile(rf"^def {re.escape(name)}\(.*?(?=^def |\Z)", re.M | re.S)
    m = pat.search(src)
    if not m:
        raise SystemExit(f"target is missing def {name}(...)")
    block = new_src.rstrip() + "\n\n\n"
    return src[: m.start()] + block + src[m.end():]


def insert_before(src: str, anchor: str, new_src: str) -> str:
    pat = re.compile(rf"^def {re.escape(anchor)}\(", re.M)
    m = pat.search(src)
    if not m:
        raise SystemExit(f"insert anchor def {anchor} not found")
    block = new_src.rstrip() + "\n\n\n"
    return src[: m.start()] + block + src[m.end() - len(m.group(0)):] if False else src[: m.start()] + block + src[m.start():]


def main() -> None:
    new_funcs: dict[str, str] = {}
    for path in FUNC_FILES:
        got = split_funcs(path.read_text())
        print(f"  {path.name}: {', '.join(got)}")
        new_funcs.update(got)

    src = TARGET.read_text()
    existing = {m.group(1) for m in re.finditer(r"^def ([A-Za-z_][A-Za-z0-9_]*)\(", src, re.M)}

    replace_names = [n for n in new_funcs if n in existing]
    insert_names = [n for n in new_funcs if n not in existing]
    # Replace from the end of the file forward so earlier offsets stay valid
    # if we work one at a time from last occurrence... actually we re-search
    # each time, so order does not matter as long as names are unique.
    for name in replace_names:
        src = replace_func(src, name, new_funcs[name])
        print(f"replaced {name}")

    # Insert new helpers just before cab_nose_stations (used by build_module).
    if insert_names:
        block = "\n\n".join(new_funcs[n].rstrip() for n in insert_names) + "\n\n\n"
        src = insert_before(src, "cab_nose_stations", block)
        print(f"inserted before cab_nose_stations: {', '.join(insert_names)}")

    # Materials: greyer HVAC, plus valance / chrome / dest.
    old_fairing = '"fairing": make_mat("fairing", (0.867, 0.886, 0.910), 0.40, 0.38),'
    new_fairing = (
        '"fairing": make_mat("fairing", (0.52, 0.54, 0.57), 0.45, 0.42),\n'
        '        "valance": make_mat("valance", (0.04, 0.04, 0.045), 0.30, 0.48),\n'
        '        "chrome": make_mat("chrome", (0.75, 0.76, 0.78), 0.85, 0.18),\n'
        '        "dest": make_mat("dest", (0.06, 0.07, 0.08), 0.20, 0.35),'
    )
    if old_fairing not in src:
        raise SystemExit("fairing material line not found")
    src = src.replace(old_fairing, new_fairing, 1)
    print("updated materials")

    # Docstring: note the shape pass is matched to the ION Freedom photos.
    old_doc = "Shape ideas (raked wraparound nose, rounded roof\nshoulders) are inspired by the Gold Coast Flexity 2 as a visual reference only.\nProportions follow the ION Flexity Freedom"
    new_doc = (
        "The shell is matched to CC0 ION Flexity Freedom photographs (514 side,\n"
        "504B / 501B front and 3/4): blunt rounded nose, wraparound windscreen,\n"
        "per-module window/door layout, low roof HVAC and bogie skirts.\n"
        "Proportions follow the ION Flexity Freedom"
    )
    if old_doc not in src:
        print("WARNING: docstring snippet not found, skipping")
    else:
        src = src.replace(old_doc, new_doc, 1)
        print("updated docstring")

    TARGET.write_text(src)
    print(f"wrote {TARGET} ({len(src.splitlines())} lines)")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
