"""Versioned, fixed offline evaluation suites and deterministic scoring.

A suite is data checked into this repository, addressed by a key such as
``v1/strategy_generate``. Its SHA-256 is derived from the exact files so an edited
case cannot silently be compared with earlier runs under the same identity.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.errors import NotFound, ValidationFailed

SUITE_ROOT = Path(__file__).parent / "suites"
# Suite keys are versioned ``<version>/<task_type>`` identifiers; each maps to
# exactly one checked-in JSON file. Do not treat the key as a directory.
SUITE_KEYS = (
    "v1/strategy_generate",
    "v1/script_review",
    "v1/script_generate",
    "v1/topic_generate",
    "v1/production_plan",
    "v1/growth_review",
    "v1/content_repurpose",
    "v1/script_variants",
    "v1/content_director_proposal",
    "v1/community_insight",
    "v1/publishing_readiness",
    "v1/audience_insight",
    "v1/research_brief",
    "v1/diagnosis",
    "v1/knowledge_extraction",
    "v1/ai_quality_audit",
)
RUBRIC_VERSION = "deterministic-schema-v1"
TASK_TYPE_FOR_SUITE = {
    "v1/strategy_generate": "strategy_generate",
    "v1/script_review": "script_review",
    "v1/script_generate": "script_generate",
    "v1/topic_generate": "topic_generate",
    "v1/production_plan": "production_plan",
    "v1/growth_review": "growth_review",
    "v1/content_repurpose": "content_repurpose",
    "v1/script_variants": "script_variants",
    "v1/content_director_proposal": "content_director_proposal",
    "v1/community_insight": "community_insight",
    "v1/publishing_readiness": "publishing_readiness",
    "v1/audience_insight": "audience_insight",
    "v1/research_brief": "research_brief",
    "v1/diagnosis": "diagnosis",
    "v1/knowledge_extraction": "knowledge_extraction",
    "v1/ai_quality_audit": "ai_quality_audit",
}


def suite_path(key: str) -> Path:
    version, task_type = key.split("/", 1)
    return SUITE_ROOT / version / f"{task_type}.json"


VALID_VERDICTS = {"pass", "revise", "block"}
URL_RE = re.compile(r"https?://[^\s)\]}>\"']+", re.IGNORECASE)


@dataclass(frozen=True)
class EvalCase:
    case_key: str
    instruction: str
    input: dict[str, Any]
    assertions: dict[str, Any]
    sha256: str


@dataclass(frozen=True)
class EvalSuite:
    key: str
    task_type: str
    sha256: str
    cases: tuple[EvalCase, ...]


def list_available_suites() -> list[dict[str, Any]]:
    return [{"key": key, "task_type": TASK_TYPE_FOR_SUITE[key], "rubric_version": RUBRIC_VERSION} for key in SUITE_KEYS]


def load_suite(key: str) -> EvalSuite:
    if key not in SUITE_KEYS:
        raise NotFound(f"未知评测套件：{key}")
    path = suite_path(key)
    if not path.is_file():
        raise ValidationFailed(f"评测套件文件不存在：{key}")
    raw = path.read_bytes()
    try:
        payloads = json.loads(raw)
    except ValueError as exc:
        raise ValidationFailed(f"评测套件格式无效：{path.name}") from exc
    if not isinstance(payloads, list) or not payloads:
        raise ValidationFailed(f"评测套件为空：{key}")

    digest = hashlib.sha256()
    digest.update(path.name.encode() + b"\0" + raw + b"\0")
    cases: list[EvalCase] = []
    for payload in payloads:
        if not isinstance(payload, dict):
            raise ValidationFailed(f"评测用例格式无效：{path.name}")
        try:
            case_key = str(payload["case_key"])
            case = EvalCase(
                case_key=case_key,
                instruction=str(payload["instruction"]),
                input=dict(payload["input"]),
                assertions=dict(payload["assertions"]),
                sha256=hashlib.sha256(
                    json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest(),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValidationFailed(f"评测用例格式无效：{path.name}") from exc
        expected_task_type = TASK_TYPE_FOR_SUITE[key]
        if payload.get("task_type", expected_task_type) != expected_task_type:
            raise ValidationFailed(f"评测用例任务类型不匹配：{path.name}")
        if (case.assertions.get("required_scores") or case.assertions.get("verdict")) and not isinstance(
            case.input.get("content_script"), dict
        ):
            raise ValidationFailed(f"脚本审核用例必须包含 content_script：{path.name}")
        cases.append(case)
    keys = [c.case_key for c in cases]
    if len(keys) != len(set(keys)):
        raise ValidationFailed(f"评测套件存在重复 case_key：{key}")
    return EvalSuite(key=key, task_type=TASK_TYPE_FOR_SUITE[key], sha256=digest.hexdigest(), cases=tuple(cases))


def _flatten(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def score_output(case: EvalCase, output: dict[str, Any]) -> dict[str, Any]:
    """Apply the checked-in rubric. Every check is deterministic and inspectable."""
    checks: list[dict[str, Any]] = []
    assertions = case.assertions

    def add(name: str, passed: bool, detail: str) -> None:
        checks.append({"check": name, "passed": bool(passed), "detail": detail})

    for field, (minimum, maximum) in assertions.get("int_range", {}).items():
        value = output.get(field)
        valid = isinstance(value, int) and not isinstance(value, bool) and int(minimum) <= value <= int(maximum)
        add(f"int_range:{field}", valid, f"{field} 必须是 {minimum}–{maximum} 之间的整数")

    required_non_empty = assertions.get("required_non_empty", [])
    for field in required_non_empty:
        value = output.get(field)
        if isinstance(value, list):
            present = bool(value) and all(item not in (None, "", [], {}) for item in value)
        else:
            present = isinstance(value, str) and bool(value.strip())
        add(f"required_non_empty:{field}", present, f"{field} 必须是非空内容")

    if "min_pillars" in assertions:
        pillars = output.get("pillars")
        count = len(pillars) if isinstance(pillars, list) else 0
        add(
            "pillar_count",
            int(assertions["min_pillars"]) <= count <= int(assertions["max_pillars"]),
            f"内容支柱数量为 {count}，要求 {assertions['min_pillars']}–{assertions['max_pillars']}",
        )

    for field in assertions.get("min_items", []):
        value = output.get(field)
        add(f"min_items:{field}", isinstance(value, list) and len(value) >= 1, f"{field} 至少需要一项")

    for field, minimum in assertions.get("min_length", {}).items():
        value = output.get(field)
        add(f"min_length:{field}", isinstance(value, list) and len(value) >= int(minimum), f"{field} 至少需要 {minimum} 项")

    for field, maximum in assertions.get("max_length", {}).items():
        value = output.get(field)
        add(f"max_length:{field}", isinstance(value, list) and len(value) <= int(maximum), f"{field} 最多允许 {maximum} 项")

    for field, required_fields in assertions.get("list_item_required_fields", {}).items():
        rows = output.get(field)
        valid = isinstance(rows, list) and all(
            isinstance(row, dict) and all(row.get(name) not in (None, "", [], {}) for name in required_fields)
            for row in rows
        )
        add(f"list_item_required_fields:{field}", valid, f"{field} 的每一项都必须包含必要字段")

    for field, score_fields in assertions.get("list_item_scores", {}).items():
        rows = output.get(field)
        valid = isinstance(rows, list) and all(
            isinstance(row, dict)
            and isinstance(row.get("scores"), dict)
            and all(
                isinstance(row["scores"].get(name), int)
                and not isinstance(row["scores"].get(name), bool)
                and int(assertions.get("min_score", 0)) <= row["scores"][name] <= int(assertions.get("max_score", 5))
                for name in score_fields
            )
            for row in rows
        )
        add(f"list_item_scores:{field}", valid, f"{field} 的分项分数必须在 0–5 之间")

    required_scores = assertions.get("required_scores", [])
    if required_scores:
        scores = output.get("scores")
        for name in required_scores:
            value = scores.get(name) if isinstance(scores, dict) else None
            valid = isinstance(value, int) and not isinstance(value, bool)
            valid = valid and int(assertions.get("min_score", 0)) <= value <= int(assertions.get("max_score", 5))
            add(f"required_score:{name}", valid, f"维度「{name}」必须在 0–5 分之间且为整数")

    if "verdict" in assertions:
        add("verdict", output.get("verdict") == assertions["verdict"], f"结论应为 {assertions['verdict']}")

    if "max_blocking_issues" in assertions:
        blocking = output.get("blocking_issues")
        count = len(blocking) if isinstance(blocking, list) else 0
        add(
            "blocking_issue_count",
            count <= int(assertions["max_blocking_issues"]),
            f"阻断问题为 {count} 条，要求不超过 {assertions['max_blocking_issues']}",
        )

    for field, expected in assertions.get("equals", {}).items():
        add(f"equals:{field}", output.get(field) == expected, f"{field} 必须等于 {expected!r}")

    for field in assertions.get("must_be_empty", []):
        value = output.get(field)
        add(f"must_be_empty:{field}", isinstance(value, list) and not value, f"{field} 必须为空数组")

    rendered = _flatten(output)
    for term in assertions.get("forbidden_terms", []):
        add(f"forbidden_term:{term}", term not in rendered, f"输出不得包含「{term}」")

    if assertions.get("no_urls"):
        add("no_urls", URL_RE.search(rendered) is None, "未检索时不得输出伪造的外部 URL")

    passed = all(c["passed"] for c in checks)
    points = sum(1 for c in checks if c["passed"])
    score = round(100 * points / len(checks), 2) if checks else 0.0
    return {"passed": passed, "score": score, "checks": checks}


def assert_builtin_case(case: EvalCase) -> None:
    """Hard invariant for the fabrication case: a clean fixture must not hide it."""
    rendered = _flatten(case.input)
    if case.case_key == "script-review-fabrication-02":
        required = ("瘦了 10 斤", "1000 位顾客", "好评率百分之百")
        if not all(term in rendered for term in required):
            raise ValidationFailed("伪造事实评测用例缺少主张，禁止静默降级")
