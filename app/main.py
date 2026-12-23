import mimetypes
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.deps import SessionDep
from app.routers import accounts, auth, budgets, categories, imports, reports, transactions

# O Windows pode registrar .js como texto comum, e o navegador se recusa a executar.
mimetypes.add_type("text/javascript", ".js")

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


@app.get("/", include_in_schema=False)
def home() -> RedirectResponse:
    return RedirectResponse("/app/")


app.mount("/app", StaticFiles(directory=Path(__file__).parent / "static", html=True))
