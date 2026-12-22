"""Leitura de extratos bancários em CSV. Não acessa banco de dados nem HTTP."""

import csv
import hashlib
import io
import re
import unicodedata
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

MAX_ROWS = 5000
HEADER_SEARCH_LINES = 20
DESCRIPTION_LENGTH = 200

# Nomes aceitos por campo, sem acento e em minúsculas, em ordem de preferência.
ALIASES = {
    "date": ("data", "data lancamento", "data do lancamento", "date"),
    "description": ("descricao", "historico", "description"),
    "amount": ("valor", "valor (r$)", "amount"),
    "id": ("identificador", "id"),
}
REQUIRED = ("date", "description", "amount")

# 1.234,56 ou 1234,56
_BRAZILIAN = re.compile(r"[+-]?([0-9]{1,3}(\.[0-9]{3})+|[0-9]+),[0-9]{1,2}")
# 1234 ou 1234.56. "1.234" fica de fora por ser ambíguo.
_PLAIN = re.compile(r"[+-]?[0-9]+(\.[0-9]{1,2})?")


@dataclass(frozen=True)
class LineError:
    line: int
    message: str


class StatementError(Exception):
    def __init__(self, message: str, errors: list[LineError] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.errors = errors or []


@dataclass(frozen=True)
class Entry:
    occurred_on: date
    description: str
    amount: Decimal  # positivo entra, negativo sai
    import_key: str


def parse_date(text: str) -> date:
    for pattern in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text.strip(), pattern).date()
        except ValueError:
            continue
    raise ValueError(f"data inválida: {text[:30]!r}")


def parse_amount(text: str) -> Decimal:
    clean = re.sub(r"\s|R\$", "", text).replace("\u2212", "-")
    if _BRAZILIAN.fullmatch(clean):
        clean = clean.replace(".", "").replace(",", ".")
    elif not _PLAIN.fullmatch(clean):
        raise ValueError(f"valor inválido: {text[:30]!r}")
    amount = Decimal(clean).quantize(Decimal("0.01")) if len(clean) <= 20 else Decimal("Infinity")
    if amount == 0:
        raise ValueError("o valor não pode ser zero")
    if abs(amount) >= Decimal("1e10"):
        raise ValueError("valor alto demais")
    return amount


def parse_statement(content: bytes) -> list[Entry]:
    """Lê o arquivo inteiro. Se alguma linha for inválida, nenhuma é devolvida."""
    text = _decode(content)
    try:
        return _parse_rows(text)
    except csv.Error as error:
        raise StatementError("O arquivo não é um CSV válido") from error


def _decode(content: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\0" not in text:
            return text
    raise StatementError("O arquivo não é um CSV de texto")


def _normalize(name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", name)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(plain.casefold().split())


def _find_columns(row: list[str]) -> dict[str, int] | None:
    names = [_normalize(cell) for cell in row]
    columns = {}
    for field, aliases in ALIASES.items():
        match = next((alias for alias in aliases if alias in names), None)
        if match is not None:
            columns[field] = names.index(match)
    return columns if all(field in columns for field in REQUIRED) else None


def _parse_rows(text: str) -> list[Entry]:
    for delimiter in (";", ",", "\t"):
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
        # Alguns bancos colocam nome e período antes do cabeçalho.
        for _, header in zip(range(HEADER_SEARCH_LINES), reader, strict=False):
            columns = _find_columns(header)
            if columns is not None:
                rows = ((reader.line_num, row) for row in reader)
                return _parse_entries(rows, columns, len(header))
    raise StatementError(
        "Cabeçalho não encontrado. São necessárias as colunas data, descrição e valor"
    )


def _parse_entries(
    rows: Iterator[tuple[int, list[str]]], columns: dict[str, int], width: int
) -> list[Entry]:
    entries: list[Entry] = []
    errors: list[LineError] = []
    seen: Counter[str] = Counter()
    for line, row in rows:
        if not any(cell.strip() for cell in row):
            continue
        if len(entries) + len(errors) >= MAX_ROWS:
            raise StatementError(f"O arquivo passa do limite de {MAX_ROWS} lançamentos")
        try:
            entries.append(_parse_entry(row, columns, width, seen))
        except ValueError as error:
            errors.append(LineError(line, str(error)))
    if errors:
        raise StatementError("O arquivo tem linhas inválidas. Nada foi importado", errors)
    if not entries:
        raise StatementError("O arquivo não tem lançamentos")
    return entries


def _parse_entry(row: list[str], columns: dict[str, int], width: int, seen: Counter[str]) -> Entry:
    # Coluna a mais costuma ser vírgula decimal sem aspas: ler assim trocaria o valor.
    if len(row) <= max(columns.values()) or any(cell.strip() for cell in row[width:]):
        raise ValueError("número de colunas diferente do cabeçalho")
    occurred_on = parse_date(row[columns["date"]])
    amount = parse_amount(row[columns["amount"]])
    description = " ".join(row[columns["description"]].split())
    bank_id = row[columns["id"]].strip() if "id" in columns else ""

    identity = f"id|{bank_id}" if bank_id else f"row|{occurred_on}|{amount}|{description}"
    seen[identity] += 1
    if bank_id and seen[identity] > 1:
        raise ValueError(f"identificador repetido: {bank_id[:50]!r}")
    # A ordem distingue compras iguais no mesmo dia, que são lançamentos legítimos.
    key = hashlib.sha256(f"{identity}|{seen[identity]}".encode()).hexdigest()
    return Entry(occurred_on, description[:DESCRIPTION_LENGTH], amount, key)
