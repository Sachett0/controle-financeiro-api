from collections.abc import Sequence

from fastapi import APIRouter, status
from sqlalchemy import select

from app.deps import CurrentUser, SessionDep, commit_or_conflict, get_owned
from app.models import Category
from app.schemas import CategoryCreate, CategoryOut, CategoryRename

router = APIRouter(prefix="/categories", tags=["categories"])

DUPLICATE = "Já existe uma categoria desse tipo com esse nome"


@router.post("", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(data: CategoryCreate, user: CurrentUser, session: SessionDep) -> Category:
    category = Category(user_id=user.id, **data.model_dump())
    session.add(category)
    commit_or_conflict(session, DUPLICATE)
    return category


@router.get("", response_model=list[CategoryOut])
def list_categories(user: CurrentUser, session: SessionDep) -> Sequence[Category]:
    return session.scalars(
        select(Category).where(Category.user_id == user.id).order_by(Category.kind, Category.name)
    ).all()


@router.patch("/{category_id}", response_model=CategoryOut)
def rename_category(
    category_id: int, data: CategoryRename, user: CurrentUser, session: SessionDep
) -> Category:
    """O tipo não pode mudar: isso inverteria o sinal das transações já lançadas."""
    category = get_owned(session, Category, category_id, user)
    category.name = data.name
    commit_or_conflict(session, DUPLICATE)
    return category


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(category_id: int, user: CurrentUser, session: SessionDep) -> None:
    session.delete(get_owned(session, Category, category_id, user))
    commit_or_conflict(session, "A categoria possui transações ou orçamento")
