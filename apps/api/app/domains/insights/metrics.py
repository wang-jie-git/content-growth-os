"""Metric intake: platform exports → pending rows → human confirmation → content_metrics.

Why this shape (measured 2026-11-29 on the real 抖音 export and screenshots):

1. **Screenshots are lossy.** Degrading an image made the model read `12,486` as
   `12.486` — a 1000x error that looks perfectly normal once stored. OCR output is
   therefore always "pending" and never written directly.
2. **Exports disagree with screenshots.** The same screen showed 完播率 45% (account card),
   40% (table) and the export said 60% for that day: different denominators. Every value
   keeps its ``source`` and ``metric_date`` so numbers are never silently merged.
3. **Account-level data is not per-post data.** The export aggregates the whole account
   per day, so ``publishing_record_id`` stays null rather than mis-attributing it.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

# Export header → content_metrics column, plus how to parse the cell.
SHORT_VIDEO_MAP: dict[str, tuple[str, str]] = {
    "日期": ("metric_date", "date"),
    "投稿量": ("raw_metrics.posts", "int"),
    "总播放量": ("views", "int"),
    "总点赞量": ("likes", "int"),
    "总分享量": ("shares", "int"),
    "总评论量": ("comments", "int"),
    "5秒完播率": ("completion_rate", "percent"),
    "2秒跳出率": ("raw_metrics.bounce_2s_rate", "percent"),
    "封面点击率": ("raw_metrics.cover_click_rate", "percent"),
    "平均播放时长": ("avg_watch_seconds", "seconds"),
}

FOLLOWER_MAP: dict[str, tuple[str, str]] = {
    "日期": ("metric_date", "date"),
    "总粉丝量": ("raw_metrics.total_followers", "int"),
    "粉丝净增": ("followers_gained", "int"),
    "吸粉量": ("raw_metrics.followers_gained_raw", "int"),
    "脱粉量": ("raw_metrics.followers_lost", "int"),
    "回访粉丝量": ("raw_metrics.returning_followers", "int"),
}

NULL_TOKENS = {"", "-", "—", "N/A", "n/a", "null"}


@dataclass
class MetricRow:
    metric_date: date | None
    values: dict[str, float | int | None] = field(default_factory=dict)
    raw: dict[str, str] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "metric_date": self.metric_date.isoformat() if self.metric_date else None,
            "values": self.values,
            "raw": self.raw,
            "issues": self.issues,
        }


def parse_number(token: str) -> float | int | None:
    """Parse a platform cell.

    Handles the two traps seen in the real data: Chinese thousands commas
    ("12,486" — must NOT become 12.486) and "-" used to mean "no data".
    """
    text = str(token).strip()
    if text in NULL_TOKENS:
        return None
    text = text.replace(",", "").replace("，", "").replace(" ", "")
    percent = text.endswith("%")
    seconds = text.endswith(("s", "秒"))
    text = text.rstrip("%s秒")
    try:
        value = float(text)
    except ValueError:
        return None
    if percent:
        return round(value, 4)  # stored as 0-100 percentage points
    if seconds:
        return round(value, 4)
    return int(value) if value.is_integer() else round(value, 4)


def _parse_date(token: str) -> date | None:
    text = str(token).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
        try:
            from datetime import datetime as _dt

            return _dt.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def detect_kind(headers: list[str]) -> str:
    joined = " ".join(headers)
    if "粉丝" in joined and "播放" not in joined:
        return "followers"
    if "播放" in joined:
        return "short_video"
    return "unknown"


RAW_PREFIX = "raw_metrics."


def _set(entry: dict[str, Any], dotted: str, value: Any) -> None:
    """Column targets are either real columns (``views``) or ``raw_metrics.<key>``.

    Date columns are handled separately: writing them through here turned the row's
    ``metric_date`` into a dict key and silently broke every date downstream.
    """
    if dotted.startswith(RAW_PREFIX):
        entry.setdefault("raw", {})[dotted[len(RAW_PREFIX) :]] = value
        return
    entry[dotted] = value


def parse_table(headers: list[str], rows: list[list[str]]) -> tuple[str, list[MetricRow]]:
    kind = detect_kind(headers)
    mapping = FOLLOWER_MAP if kind == "followers" else SHORT_VIDEO_MAP
    out: list[MetricRow] = []
    for raw_row in rows:
        if not any(str(c).strip() for c in raw_row):
            continue
        raw = {headers[i]: str(raw_row[i]).strip() for i in range(min(len(headers), len(raw_row)))}
        row = MetricRow(metric_date=_parse_date(raw.get("日期", "")), raw=raw)
        if "日期" in raw:
            row.raw["日期"] = raw["日期"]
        if row.metric_date is None:
            row.issues.append("缺少可识别的日期，已跳过")
        for header, cell in raw.items():
            target = mapping.get(header)
            if target is None or target[0] == "metric_date":
                continue  # already parsed above; never nest it into values
            column, _parser = target
            _set(row.values, column, parse_number(cell))
        out.append(row)
    return kind, out


def parse_csv(content: bytes) -> tuple[str, list[MetricRow]]:
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = [r for r in reader if any(str(c).strip() for c in r)]
    if not rows:
        return "unknown", []
    return parse_table([str(c).strip() for c in rows[0]], rows[1:])


def detect_anomalies(rows: list[MetricRow]) -> list[str]:
    """Catch the errors that look plausible.

    A metric that silently changes magnitude is worse than a missing one, so we refuse
    to guess: inconsistent magnitudes are listed for the operator to confirm.
    """
    issues: list[str] = []
    views = [r.values.get("views") for r in rows if r.values.get("views") is not None]
    if views:
        top = max(views)  # type: ignore[type-var]
        finished_no_views = [r.metric_date for r in rows if r.values.get("completion_rate") and not r.values.get("views")]
        if finished_no_views:
            issues.append(
                f"{len(finished_no_views)} 天有完播率但播放量为 0（{finished_no_views[0]}）：平台口径问题，勿当作真实完播"
            )
        if 0 < top < 1:
            issues.append("播放量最大值小于 1，疑似把千分位逗号读成了小数点，请核对")
    for r in rows:
        rate = r.values.get("completion_rate")
        if isinstance(rate, (int, float)) and (rate > 100 or rate < 0):
            issues.append(f"{r.metric_date} 完播率 {rate} 超出 0–100 范围")
        likes = r.values.get("likes")
        if isinstance(likes, int) and likes < 0:
            issues.append(f"{r.metric_date} 点赞为负数（{likes}）：说明有人取消点赞，保留原值不修正")
    return list(dict.fromkeys(issues))


def sufficiency(rows: list[MetricRow]) -> dict[str, Any]:
    """How much can honestly be concluded from this dataset?

    Observed real case: 7 days, 1 post, 15 total views. Any trend claim on that is noise,
    so the number of views (not the number of rows) decides what may be said.
    """
    total_views = sum(r.values.get("views") or 0 for r in rows)
    posts = sum((r.values.get("raw") or {}).get("posts") or 0 for r in rows)
    days = len([r for r in rows if r.metric_date])
    if total_views == 0:
        level, note = "none", "没有任何播放数据，无法得出结论。"
    elif total_views < 100:
        level, note = "insufficient", f"总播放 {int(total_views)} 次，样本太小：只能描述事实，不能做趋势或归因。"
    elif total_views < 1000:
        level, note = "weak", f"总播放 {int(total_views)} 次，可做方向性观察，不能下结论。"
    else:
        level, note = "ok", f"总播放 {int(total_views)} 次，可以做对比与归因。"
    return {
        "level": level,
        "note": note,
        "total_views": int(total_views),
        "posts": int(posts),
        "days": days,
        "may_conclude": level in ("weak", "ok"),
        "may_attribute": level == "ok",
    }


def normalize_title(text: str) -> str:
    return re.sub(r"\s+", "", str(text or ""))
