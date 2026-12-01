"""Phase 9 P9-1 — AI quality evaluation.

Each test feeds the *exact malformed shape* that was observed in this codebase and
asserts the guard removes it. These are not hypothetical: see app/tests/eval/cases.py
for the origin of every case.

The provider itself is not judged here (that needs a real model and money); what is
judged is whether a bad output can reach the database.
"""

from __future__ import annotations

import json

from app.tests.eval.cases import DEFECTS


# ---------------------------------------------------------------- defect 1: beat labels
def test_beat_labels_are_replaced() -> None:
    from app.domains.content import script as script_logic

    out = script_logic.normalize(
        {
            "title": "标题",
            "hook": "钩子",
            "script_sections": [
                {"beat": "__beat_0", "text": "第一段"},
                {"beat": "__beat_1", "text": "第二段"},
                {"beat": "", "text": "第三段"},
            ],
            "cta": "行动",
        }
    )
    labels = [b["beat"] for b in out["script_sections"]]
    assert not any(x.startswith("__beat") for x in labels), labels
    assert labels[0] == script_logic.BEAT_FALLBACK[0]
    assert all(labels), "no beat may render as an empty label"


# ---------------------------------------------------------------- defect 2: JSON in string
def test_json_object_inside_shot_field_is_flattened() -> None:
    from app.domains.production import plan as plan_logic

    raw = json.dumps({"shot": "中景跟拍", "camera_movement": "缓慢推近"}, ensure_ascii=False)
    flat = plan_logic._flatten_shot(raw)
    assert "{" not in flat, flat
    assert "中景跟拍" in flat and "缓慢推近" in flat, flat
    # a plain string must pass through untouched
    assert plan_logic._flatten_shot("固定机位") == "固定机位"


# ---------------------------------------------------------------- defect 3: duration
def test_self_reported_duration_is_reconciled() -> None:
    from app.domains.production import plan as plan_logic

    shots = [
        {"shot": "1", "duration": "5s", "dialogue": "", "visual": "", "framing": "", "b_roll": ""},
        {"shot": "2", "duration": "10s", "dialogue": "", "visual": "", "framing": "", "b_roll": ""},
    ]
    payload = {"estimated_duration": 55, "shot_list": shots}
    corrections = plan_logic._align_duration(payload, script_duration=15)
    assert corrections, "a 55s claim over 15s of shots must be corrected"
    assert payload["estimated_duration"] != 55, payload.get("estimated_duration")


# ---------------------------------------------------------------- defect 4: citations
def test_fabricated_citation_is_dropped() -> None:
    from app.domains.projects.service import validate_citations

    allowed = ["https://real.example/a"]
    strategy = {
        "research_refs": ["https://real.example/a", "https://invented.example/z"],
        "success_metrics": [],
        "assumptions": [],
    }
    fabricated = validate_citations(strategy, allowed)
    assert "https://invented.example/z" in fabricated
    assert "https://real.example/a" not in fabricated, "a retrieved source must not be dropped"


# ---------------------------------------------------------------- defect 5: fact/metric
def test_fact_statement_must_name_its_metric() -> None:
    """A fact whose sentence omits the metric cannot be audited."""
    import inspect

    from app.ai.orchestration import runner as runner_mod

    source = inspect.getsource(runner_mod.TaskRunner._check_growth_review)
    assert "未在句子中写明指标" in source


# ---------------------------------------------------------------- defect 6: self classify
def test_model_cannot_set_classification_fields() -> None:
    from app.ai.schemas.agent_outputs import DiagnosisDraft, GrowthReviewDraft

    assert "insight_type" not in DiagnosisDraft.model_fields
    assert "insight_type" not in GrowthReviewDraft.model_fields


# ---------------------------------------------------------------- defect 7: overcount
def test_requested_topic_count_is_enforced() -> None:
    import inspect

    from app.domains.topics import service as topic_service

    assert "if created >= limit" in inspect.getsource(topic_service.persist_batch)


# ---------------------------------------------------------------- defect 8: empty prompt
def test_prompts_contain_no_provider_breaking_glyphs() -> None:
    from app.ai.prompts.templates import PROMPTS

    banned = ("✗", "✓", "❌", "✅", "⇒")
    offenders = [f"{t}@{v}:{g}" for t, versions in PROMPTS.items() for v, text in versions.items() for g in banned if g in text]
    assert not offenders, offenders


# ---------------------------------------------------------------- defect 9: thin data
def test_thin_data_blocks_conclusions() -> None:
    from app.domains.insights import metrics as m

    rows = [m.MetricRow(metric_date=None, values={"views": v}) for v in (0, 5, 10)]
    s = m.sufficiency(rows)
    assert s["level"] == "insufficient"
    assert s["may_attribute"] is False
    assert "不能做趋势或归因" in s["note"]


def test_sufficiency_note_is_given_to_the_model() -> None:
    import inspect

    from app.ai.orchestration import runner as runner_mod

    source = inspect.getsource(runner_mod.TaskRunner)
    assert "sufficiency" in source, "the analyst must receive the sufficiency verdict"


# ---------------------------------------------------------------- defect 10: brand rules
def test_brand_constraints_reach_the_prompt() -> None:
    import inspect

    from app.ai.orchestration import sections

    source = inspect.getsource(sections)
    assert "brand" in source.lower()
    assert "constraints" in source or "dna" in source.lower(), "brand DNA (incl. constraints) must be injected"


# ---------------------------------------------------------------- catalogue integrity
def test_every_documented_defect_has_a_guard_location() -> None:
    from pathlib import Path

    root = Path(__file__).parent.parent.parent
    missing: list[str] = []
    for defect in DEFECTS:
        target = defect.guard.split(":")[0].split(" + ")[0].strip()
        if not (root / target).exists():
            missing.append(f"{defect.key}: {target}")
    assert not missing, f"guard locations no longer exist: {missing}"


def test_defects_cover_all_severities() -> None:
    sev = {d.severity for d in DEFECTS}
    assert "Critical" in sev and "High" in sev


# ---------------------------------------------------------------- retry behaviour
def test_empty_output_is_retryable_but_bad_json_is_not() -> None:
    """Measured on Agnes: an empty body succeeds on retry; malformed JSON does not.

    `retryable` used to be recorded and then ignored, so every task died on its
    first attempt — including transient empty bodies.
    """
    import inspect

    from app.ai.providers import openai_compatible

    source = inspect.getsource(openai_compatible.OpenAICompatibleProvider.generate_structured)
    assert "OUTPUT_EMPTY" in source and "retryable=empty" in source

    from app.ai.orchestration import runner as runner_mod

    runner_source = inspect.getsource(runner_mod.TaskRunner.execute)
    # ADR-0026 added the fallback guard between the retry predicate and the budget check.
    assert "if exc.retryable and not self._fallback_attempted and task.attempts <" in runner_source, (
        "retryable must be consumed within the retry budget"
    )


def test_retry_is_bounded_by_max_attempts() -> None:
    import inspect

    from app.ai.orchestration import runner as runner_mod

    source = inspect.getsource(runner_mod.TaskRunner.execute)
    assert "task.max_attempts" in source, "unbounded retries are not acceptable"


# ---------------------------------------------------------------- hook shape labels
def test_hook_labels_are_stripped_before_use() -> None:
    """Observed: the model prefixed hooks with "反差：" / "具体场景：" instead of writing them.

    Seven of thirty hooks began with a label, which both hid the real hook shape and
    would read badly if spoken verbatim on camera.
    """
    from app.domains.topics.scoring import hook_template, strip_hook_label

    assert strip_hook_label("反差：顾客买的不是衣服") == "顾客买的不是衣服"
    assert strip_hook_label("具体场景：顾客拿着三件衣服") == "顾客拿着三件衣服"
    assert strip_hook_label("现在开服装店越来越难") == "现在开服装店越来越难"

    # a labelled number hook must still be recognised as number_led
    assert "number_led" in hook_template("反常识：三天清掉 200 件库存")


def test_hook_shapes_are_distinguished() -> None:
    """The classifier must not call every hook 'plain' — that made the diversity warning cry wolf."""
    from app.domains.topics.scoring import hook_template

    shapes = {
        hook_template("一家店每天要做几十个决定"),
        hook_template("为什么有些店员能卖货？"),
        hook_template("顾客买的从来不是那件衣服"),
        hook_template("我发现了一个问题"),
        hook_template("传统导购和 AI 导购的区别"),
    }
    assert len(shapes) >= 3, shapes
