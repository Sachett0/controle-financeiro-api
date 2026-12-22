from decimal import Decimal

from fastapi import APIRouter, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.deps import CurrentUser, SessionDep, commit_or_conflict, get_owned
from app.models import Account, Category, CategoryKind, Transaction
from app.schemas import AccountIn, AccountOut

router = APIRouter(prefix="/accounts", tags=["accounts"])

DUPLICATE = "Já existe uma conta com esse nome"


def _with_balances(session: Session, accounts: list[Account]) -> list[AccountOut]:
    """Calcula os saldos em uma única consulta, evitando uma consulta por conta."""
    signed = case(
        (Category.kind == CategoryKind.INCOME, Transaction.amount), else_=-Transaction.amount
    )
    rows = session.execute(
        select(Transaction.account_id, func.sum(signed))
        .join(Category, Category.id == Transaction.category_id)
        .where(Transaction.account_id.in_([account.id for account in accounts]))
        .group_by(Transaction.account_id)
    )
    movements: dict[int, Decimal] = {account_id: total for account_id, total in rows}
    return [
        AccountOut(
            id=account.id,
            name=account.name,
            initial_balance=account.initial_balance,
            balance=account.initial_balance + movements.get(account.id, Decimal("0.00")),
        )
        for account in accounts
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_account(data: AccountIn, user: CurrentUser, session: SessionDep) -> AccountOut:
    account = Account(user_id=user.id, **data.model_dump())
    session.add(account)
    commit_or_conflict(session, DUPLICATE)
    return _with_balances(session, [account])[0]


@router.get("")
def list_accounts(user: CurrentUser, session: SessionDep) -> list[AccountOut]:
    accounts = session.scalars(
        select(Account).where(Account.user_id == user.id).order_by(Account.name)
    )
    return _with_balances(session, list(accounts))


@router.get("/{account_id}")
def get_account(account_id: int, user: CurrentUser, session: SessionDep) -> AccountOut:
    return _with_balances(session, [get_owned(session, Account, account_id, user)])[0]


@router.put("/{account_id}")
def update_account(
    account_id: int, data: AccountIn, user: CurrentUser, session: SessionDep
) -> AccountOut:
    account = get_owned(session, Account, account_id, user)
    account.name = data.name
    account.initial_balance = data.initial_balance
    commit_or_conflict(session, DUPLICATE)
    return _with_balances(session, [account])[0]


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(account_id: int, user: CurrentUser, session: SessionDep) -> None:
    session.delete(get_owned(session, Account, account_id, user))
    commit_or_conflict(session, "A conta possui transações")
