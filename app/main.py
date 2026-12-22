from fastapi import FastAPI
from sqlalchemy import text

from app.deps import SessionDep
from app.routers import accounts, auth, budgets, categories, imports, reports, transactions

app = FastAPI(
    title="Controle Financeiro API",
    description="Contas, categorias, transações, orçamentos e resumo mensal.",
    version="0.1.0",
)

for module in (auth, accounts, categories, transactions, imports, budgets, reports):
    app.include_router(module.router)


@app.get("/health", tags=["health"])
def health(session: SessionDep) -> dict[str, str]:
    session.execute(text("SELECT 1"))
    return {"status": "ok"}
