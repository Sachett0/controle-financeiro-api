// Conversa com a API: guarda o token, envia as requisições e traduz os erros.

const TOKEN_KEY = "token";

// sessionStorage some quando a aba fecha, então o login não fica salvo no computador.
export const session = {
  get token() {
    return sessionStorage.getItem(TOKEN_KEY);
  },
  start(token) {
    sessionStorage.setItem(TOKEN_KEY, token);
  },
  end() {
    sessionStorage.removeItem(TOKEN_KEY);
  },
};

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

const FIELDS = {
  email: "e-mail",
  password: "senha",
  name: "nome",
  amount: "valor",
  initial_balance: "saldo inicial",
  occurred_on: "data",
  description: "descrição",
  file: "arquivo",
};

function errorMessage(detail) {
  if (typeof detail === "string") return detail;
  // Erro de validação do FastAPI: uma lista com o caminho de cada campo.
  if (Array.isArray(detail)) {
    const names = detail.map((item) => FIELDS[item.loc.at(-1)] ?? item.loc.at(-1));
    return `Confira: ${[...new Set(names)].join(", ")}.`;
  }
  // Erro da importação de CSV: mensagem geral e as linhas com problema.
  if (detail?.message) {
    const lines = detail.errors.slice(0, 5).map((item) => `Linha ${item.line}: ${item.message}`);
    const hidden = detail.error_count - lines.length;
    if (hidden > 0) lines.push(`E mais ${hidden}.`);
    return [detail.message, ...lines].join("\n");
  }
  return "Algo deu errado. Tente de novo.";
}

// `body` pode ser um objeto (vira JSON), um FormData (arquivo) ou URLSearchParams (login).
export async function request(method, path, body) {
  const headers = {};
  if (session.token) headers.Authorization = `Bearer ${session.token}`;
  if (body && !(body instanceof FormData) && !(body instanceof URLSearchParams)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(path, { method, headers, body });
  } catch {
    throw new ApiError(0, "Não foi possível falar com o servidor.");
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, errorMessage(data?.detail));
  return data;
}
