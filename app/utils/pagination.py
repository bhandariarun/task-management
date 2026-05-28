"""Generic pagination helper."""

import math
from typing import TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


def paginate(items: list, total: int, page: int, size: int) -> dict:
    """Build a standard paginated response dict."""
    return {
        "items": items,
        "total": total,
        "page": page,
        "size": size,
        "pages": math.ceil(total / size) if size > 0 else 0,
    }
