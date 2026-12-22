from calendar import monthrange
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.deps import CurrentUser, SessionDep
from app.models import Category, CategoryKind, Transaction
from app.schemas import CategoryTotal, MonthlyReport

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/monthly")
def monthly_report(
    user: CurrentUser,
    session: SessionDep,
    year: Annotated[int, Query(ge=1900, le=9999)],
    month: Annotated[int, Query(ge=1, le=12)],
) -> MonthlyReport:
    total = func.sum(Transaction.amount)
    rows = session.execute(
        select(Category.id, Category.name, Category.kind, total)
        .join(Transaction, Transaction.category_id == Category.id)
        .where(
            Transaction.user_id == user.id,
            Transaction.occurred_on >= date(year, month, 1),
            Transaction.occurred_on <= date(year, month, monthrange(year, month)[1]),
        )
        .group_by(Category.id, Category.name, Category.kind)
        .order_by(total.desc(), Category.name)
    )
    by_category = [
        CategoryTotal(category_id=id_, name=name, kind=kind, total=amount)
        for id_, name, kind, amount in rows
    ]

    def total_of(kind: CategoryKind) -> Decimal:
        return sum((c.total for c in by_category if c.kind == kind), Decimal("0.00"))

    income, expense = total_of(CategoryKind.INCOME), total_of(CategoryKind.EXPENSE)
    return MonthlyReport(
        year=year,
        month=month,
        income=income,
        expense=expense,
        net=income - expense,
        by_category=by_category,
    )
