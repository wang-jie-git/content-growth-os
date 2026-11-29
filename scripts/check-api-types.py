#!/usr/bin/env python3
"""Frontend TypeScript types must match the backend schemas.

Found in Phase 9: TopicCard crashed on `talking_points.length` because the field was
renamed to `key_points` on the backend and the frontend type was never updated. A
rename is invisible to tsc (the old type is internally consistent), so the mismatch
only surfaces as a white screen at runtime.

This checker compares the field names the frontend declares against the fields the API
actually returns, and fails when the frontend references a field the API no longer has.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "apps/web/src"
API = ROOT / "apps/api/app"

# frontend type file → backend schema class
PAIRS = [
    ("lib/topic-types.ts", "domains/topics/schemas.py", "TopicOut", "Topic"),
]


def frontend_fields(path: Path, type_name: str) -> set[str]:
    """Only field declarations inside `export type <Name> = {...}`.

    A looser regex picked up string-literal unions (status/format values) as if they
    were fields, which produced a flood of false positives.
    """
    text = path.read_text()
    match = re.search(rf"export type {type_name} = \{{(.*?)\n\}}", text, re.DOTALL)
    if match is None:
        return set()
    return set(re.findall(r"^\s{2}(\w+)\??\s*:", match.group(1), re.MULTILINE))


def backend_fields(schema_path: Path, class_name: str) -> set[str]:
    text = schema_path.read_text()
    match = re.search(rf"class {class_name}\b.*?(?=\nclass |\Z)", text, re.DOTALL)
    if match is None:
        return set()
    return set(re.findall(r"^\s{4}(\w+)\s*:", match.group(0), re.MULTILINE))


def main() -> int:
    problems: list[str] = []
    for front_rel, back_rel, cls, front_type in PAIRS:
        front = WEB / front_rel
        back = API / back_rel
        if not front.exists() or not back.exists():
            problems.append(f"missing pair: {front_rel} / {back_rel}")
            continue
        f = frontend_fields(front, front_type)
        b = backend_fields(back, cls)
        # computed/local fields the frontend derives itself
        derived = {"score_total", "similarity"}
        stale = {x for x in f - b - derived if x not in {"id", "project_id"}}
        # only report fields the API response would never carry
        if stale:
            problems.append(f"{front_rel} declares fields {cls} no longer returns: {sorted(stale)}")
    if problems:
        print("FAIL: frontend/backend field drift")
        for p in problems:
            print("  -", p)
        return 1
    print("OK: frontend topic types match the API")
    return 0


if __name__ == "__main__":
    sys.exit(main())
