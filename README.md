# Controle Financeiro API

[![CI](https://github.com/Sachett0/controle-financeiro-api/actions/workflows/ci.yml/badge.svg)](https://github.com/Sachett0/controle-financeiro-api/actions/workflows/ci.yml)

API REST com painel web para controle financeiro pessoal: contas, categorias, receitas, despesas, orçamentos, importação de extrato CSV e resumo mensal. Cada usuário só acessa os próprios dados.

![Painel com o resumo do mês, despesas por categoria, orçamentos e transações](docs/painel.png)

*Dados fictícios.*

**Stack:** Python 3.13, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, JWT, pytest, Docker e GitHub Actions. O painel usa HTML, CSS e JavaScript, sem bibliotecas.

## Como rodar com Docker

1. Copie `.env.example` para `.env`.
2. Preencha `JWT_SECRET` com um valor aleatório de pelo menos 32 caracteres.
3. Suba os serviços:

```sh
docker compose up --build
```

O painel abre em <http://localhost:8000> e a documentação interativa em <http://localhost:8000/docs>. As migrações rodam quando a API inicia.

## Como desenvolver

Requer [uv](https://docs.astral.sh/uv/), Docker e o arquivo `.env` preenchido, como nos passos 1 e 2 acima.

```sh
uv sync
docker compose up -d db
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Verificações, as mesmas do CI:

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov=app
```

Por padrão, os testes usam SQLite em memória. No CI, usam PostgreSQL. Para usar outro banco, defina `TEST_DATABASE_URL`. **Os testes apagam as tabelas desse banco**, então nunca aponte para um banco com dados reais.

## Endpoints

| Método | Rota | Descrição |
| --- | --- | --- |
| POST | `/auth/register` | Cadastra um usuário |
| POST | `/auth/login` | Devolve o token de acesso |
| GET | `/auth/me` | Mostra o usuário logado |
| GET, POST | `/accounts` | Lista e cria contas, com saldo atual |
| GET, PUT, DELETE | `/accounts/{id}` | Consulta, altera e exclui uma conta |
| GET, POST | `/categories` | Lista e cria categorias |
| PATCH, DELETE | `/categories/{id}` | Renomeia e exclui uma categoria |
| GET, POST | `/transactions` | Lista e cria transações |
| GET, PUT, DELETE | `/transactions/{id}` | Consulta, altera e exclui uma transação |
| POST | `/transactions/import` | Importa um extrato bancário em CSV |
| GET | `/budgets?year=2026&month=1` | Compara os limites com os gastos do mês |
| POST | `/budgets` | Define o limite mensal de uma categoria de despesa |
| PUT, DELETE | `/budgets/{id}` | Altera e exclui um orçamento |
| GET | `/reports/monthly?year=2026&month=1` | Resumo do mês por categoria |
| GET | `/health` | Verifica a API e o banco |

A lista de transações aceita os filtros `start`, `end`, `account_id`, `category_id` e `kind`, com paginação por `limit` e `offset`.

## Painel

Mostra o resumo do mês, as despesas por categoria, os orçamentos e as transações, com filtros e importação de CSV. Ele usa os mesmos endpoints acima e é servido pela própria API, então não precisa de build nem de CORS.

Alterar e excluir contas ou categorias ainda só é possível pela API.

## Importação de extrato

`POST /transactions/import` recebe um formulário com o arquivo (`file`), a conta (`account_id`) e as categorias padrão de receita e despesa (`income_category_id` e `expense_category_id`).

```csv
Data;Descrição;Valor
05/01/2026;Salário;3.000,00
06/01/2026;Padaria;-10,50
```

- **Sinal:** valor positivo vira receita e negativo vira despesa. Faturas de cartão, em que a compra vem positiva, não são suportadas.
- **Formatos:** separador `;`, `,` ou tabulação, UTF-8 ou Windows-1252, datas `05/01/2026` ou `2026-01-05`.
- **Erros:** se houver linha inválida, nada é gravado e a resposta lista as linhas com problema.
- **Duplicatas:** reimportar o mesmo período ignora o que já entrou. O sistema usa o identificador do banco, quando existe, ou data, valor e descrição. Transações digitadas à mão não entram nessa comparação.
- **Limites:** 1 MB e 5.000 lançamentos por arquivo.

## Decisões de projeto

- **Dinheiro em `Decimal` e `NUMERIC(12, 2)`:** `float` acumula erros de arredondamento.
- **O tipo fica na categoria:** o valor da transação é sempre positivo, e a categoria diz se é receita ou despesa. Assim, os dois nunca se contradizem.
- **Saldo calculado, não armazenado:** ele vem do saldo inicial mais as transações, então não fica desatualizado.
- **Um limite por categoria, válido para todos os meses:** é simples de usar, mas mudar o limite também muda a comparação dos meses passados.
- **Regras garantidas pelo banco:** nomes duplicados e exclusão de itens em uso são barrados por constraints e viram resposta 409.
- **Dados de outro usuário respondem 404:** a API não revela que o registro existe.
- **Token do painel em `sessionStorage`:** o login acaba ao fechar a aba. Como um script malicioso poderia ler o token, o painel nunca insere dados como HTML e só executa scripts do próprio site.
- **Senhas com Argon2:** o login também não indica se o e-mail está cadastrado.

## Estrutura

```text
app/
  main.py        aplicação e rotas
  config.py      variáveis de ambiente
  models.py      tabelas
  schemas.py     entrada e saída da API
  statement.py   leitura do extrato CSV
  security.py    senhas e tokens
  periods.py     datas de início e fim do mês
  deps.py        sessão, usuário logado e acesso aos dados
  routers/       endpoints
  static/        painel web
migrations/      versões do banco
tests/
```
