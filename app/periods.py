from calendar import monthrange
from datetime import date
from typing import Annotated

from fastapi import Query

Year = Annotated[int, Query(ge=1900, le=9999)]
Month = Annotated[int, Query(ge=1, le=12)]


def month_bounds(year: int, month: int) -> tuple[date, date]:
    """Primeiro e último dia do mês."""
    return date(year, month, 1), date(year, month, monthrange(year, month)[1])
