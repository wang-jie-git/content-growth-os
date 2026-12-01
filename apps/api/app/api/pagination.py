"""分页参数（蓝图 §9）。

蓝图要求：`limit` 默认 20、最大 100；响应带 total 与 next_cursor。

为什么单独抽出来：之前每个列表接口都是「查出全部再包一层 Page」，
在数据量小时看不出问题，一旦某个项目积累几百条选题，页面会一次拉全量。
用一个共享依赖，新接口默认就是对的，不需要每处记得写一遍。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypeVar

from fastapi import Query

T = TypeVar("T")

DEFAULT_LIMIT = 20
MAX_LIMIT = 100


@dataclass(frozen=True)
class Pagination:
    limit: int
    offset: int

    def slice(self, rows: list[T]) -> list[T]:
        return rows[self.offset : self.offset + self.limit]

    def next_cursor(self, total: int) -> str | None:
        nxt = self.offset + self.limit
        return str(nxt) if nxt < total else None


def pagination(
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT, description="每页条数，最大 100"),
    offset: int = Query(0, ge=0, description="跳过条数"),
) -> Pagination:
    return Pagination(limit=limit, offset=offset)
