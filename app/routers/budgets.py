from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import and_, func, select

from app.deps import CurrentUser, SessionDep, commit_or_conflict, get_owned
from app.models import Budget, Category, CategoryKind, Transaction
from app.periods import Month, Year, month_bounds
from app.schemas import BudgetCreate, BudgetOut, BudgetStatus, BudgetUpdate

router = APIRouter(prefix="/budgets", tags=["budgets"])


@router.post("", response_model=BudgetOut, status_code=status.HTTP_201_CREATED)
def create_budget(data: BudgetCreate, user: CurrentUser, session: SessionDep) -> Budget:
    category = get_owned(session, Category, data.category_id, user)
    if category.kind != CategoryKind.EXPENSE:
        raise HTTPException(422, "Só categorias de despesa podem ter orçamento")
    budget = Budget(user_id=user.id, **data.model_dump())
    session.add(budget)
    commit_or_conflict(session, "A categoria já possui orçamento ou não existe mais")
    return budget


@router.get("")
def list_budgets(
    user: CurrentUser, session: SessionDep, year: Year, month: Month
) -> list[BudgetStatus]:
    """Compara cada limite com o gasto do mês. `remaining` negativo indica estouro."""
    first_day, last_day = month_bounds(year, month)
    # O período fica no JOIN, e não no WHERE, para manter orçamentos sem gastos no mês.
    in_month = and_(
        Transaction.category_id == Budget.category_id,
        Transaction.occurred_on >= first_day,
        Transaction.occurred_on <= last_day,
    )
    rows = session.execute(
        select(
            Budget.id,
            Budget.category_id,
            Budget.amount,
            Category.name,
            func.sum(Transaction.amount),
        )
        .join(Category, Category.id == Budget.category_id)
        .outerjoin(Transaction, in_month)
        .where(Budget.user_id == user.id)
        .group_by(Budget.id, Budget.category_id, Budget.amount, Category.name)
        .order_by(Category.name)
    )
    result = []
    for id_, category_id, amount, name, total in rows:
        spent = total or Decimal("0.00")
        result.append(
            BudgetStatus(
                id=id_,
                category_id=category_id,
                category_name=name,
                amount=amount,
                spent=spent,
                remaining=amount - spent,
            )
        )
    return result


@router.put("/{budget_id}", response_model=BudgetOut)
def update_budget(
    budget_id: int, data: BudgetUpdate, user: CurrentUser, session: SessionDep
) -> Budget:
    budget = get_owned(session, Budget, budget_id, user)
    budget.amount = data.amount
    session.commit()
    return budget


@router.delete("/{budget_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_budget(budget_id: int, user: CurrentUser, session: SessionDep) -> None:
    session.delete(get_owned(session, Budget, budget_id, user))
    session.commit()
