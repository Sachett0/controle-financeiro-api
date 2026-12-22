from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_session
from app.models import Account, Budget, Category, Transaction, User
from app.security import read_user_id

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

SessionDep = Annotated[Session, Depends(get_session)]


def get_current_user(token: Annotated[str, Depends(oauth2_scheme)], session: SessionDep) -> User:
    user_id = read_user_id(token)
    user = session.get(User, user_id) if user_id is not None else None
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Token inválido ou expirado",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_owned[T: (Account, Budget, Category, Transaction)](
    session: Session, model: type[T], item_id: int, user: User
) -> T:
    """Busca um registro do usuário. Registro de outra pessoa também responde 404."""
    item = session.scalar(select(model).where(model.id == item_id, model.user_id == user.id))
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{model.__name__} não encontrado")
    return item


def commit_or_conflict(session: Session, message: str) -> None:
    """Deixa o banco garantir unicidade e referências, sem corrida entre checar e gravar."""
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, message) from error
