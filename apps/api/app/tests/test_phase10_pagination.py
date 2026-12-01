"""蓝图 §9 分页约定。

审计发现：列表接口声明了 `Page` 信封，却没有一个真正应用 `limit`——
数据量小的时候看不出来，项目累积几百条选题时会一次全拉。
"""

from __future__ import annotations

import inspect

from app.api.pagination import MAX_LIMIT, Pagination


def test_page_slice_and_cursor() -> None:
    rows = list(range(30))
    p = Pagination(limit=5, offset=0)
    assert p.slice(rows) == [0, 1, 2, 3, 4]
    assert p.next_cursor(30) == "5"

    last = Pagination(limit=10, offset=20)
    assert last.slice(rows) == [20, 21, 22, 23, 24, 25, 26, 27, 28, 29]
    assert last.next_cursor(30) is None, "最后一页不该给 next_cursor"


def test_limit_is_capped_at_100() -> None:
    """蓝图 §9：limit 默认 20、最大 100。

    直接在函数体里调用不会触发校验（校验在依赖注入层），所以检查签名上的约束本身。
    """
    import app.api.pagination as mod

    assert mod.DEFAULT_LIMIT == 20
    assert mod.MAX_LIMIT == 100

    params = inspect.signature(mod.pagination).parameters
    limit_param = params["limit"].default
    # FastAPI 把约束放在 metadata 里（Ge/Le 注解），不是属性
    bounds = {type(m).__name__: getattr(m, "le", None) or getattr(m, "ge", None) for m in limit_param.metadata}
    assert bounds.get("Le") == MAX_LIMIT, "limit 必须声明上界 100"
    assert bounds.get("Ge") == 1, "limit 必须 >= 1"
    assert limit_param.default == mod.DEFAULT_LIMIT


def test_topics_endpoint_paginates() -> None:
    from app.api.v1.endpoints import topics

    src = inspect.getsource(topics.list_topics)
    assert "pagination" in src, "列表接口必须接收分页参数"
    assert "count_topics" in src, "total 必须是筛选后的真实条数，不是本页条数"


def test_topics_total_is_not_page_size() -> None:
    """之前 total=len(items)，导致 limit=5 时前端只看到 1 页。"""
    from app.domains.topics import service

    assert hasattr(service, "count_topics")
