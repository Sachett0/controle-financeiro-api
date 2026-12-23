import { ApiError, request, session } from "./api.js";

const PAGE_SIZE = 20;
const NEAR_LIMIT = 0.8;

const today = new Date();
const state = {
  year: today.getFullYear(),
  month: today.getMonth() + 1,
  offset: 0,
  total: 0,
  accounts: [],
  categories: [],
  budgets: [],
};

const $ = (selector) => document.querySelector(selector);
const money = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const percent = new Intl.NumberFormat("pt-BR", { style: "percent", maximumFractionDigits: 0 });
const formatMoney = (value) => money.format(Number(value));
const formatDate = (iso) => iso.split("-").reverse().join("/");
const pad = (number) => String(number).padStart(2, "0");
const isoDate = (year, month, day) => `${year}-${pad(month)}-${pad(day)}`;

// Os textos entram como texto, nunca como HTML. Uma descrição com <script> só aparece escrita.
function element(tag, properties = {}, ...children) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children);
  return node;
}

// ---------- Mensagens e sessão ----------

function showMessage(text, isError = false) {
  const box = $("#message");
  box.textContent = text;
  box.hidden = !text;
  box.classList.toggle("error", isError);
}

function showLogin(message = "") {
  session.end();
  document.querySelectorAll("dialog[open]").forEach((dialog) => dialog.close());
  $("#panel").hidden = true;
  $("#login").hidden = false;
  $("#login .error").textContent = message;
}

// Devolve true quando a sessão acabou e a tela de login já foi aberta.
function handledExpiredSession(error) {
  if (!(error instanceof ApiError) || error.status !== 401) return false;
  showLogin("Sua sessão terminou. Entre de novo.");
  return true;
}

async function openPanel() {
  $("#login").hidden = true;
  $("#panel").hidden = false;
  showMessage("");
  await refresh();
}

// ---------- Carregar e desenhar ----------

let lastRefresh = 0;

async function refresh() {
  const current = ++lastRefresh;
  const { year, month } = state;
  const filters = new URLSearchParams({
    start: isoDate(year, month, 1),
    end: isoDate(year, month, new Date(year, month, 0).getDate()),
    limit: PAGE_SIZE,
    offset: state.offset,
  });
  for (const [name, value] of new FormData($("#filters"))) {
    if (value) filters.set(name, value);
  }

  try {
    const period = `year=${year}&month=${month}`;
    const [accounts, categories, report, budgets, page] = await Promise.all([
      request("GET", "/accounts"),
      request("GET", "/categories"),
      request("GET", `/reports/monthly?${period}`),
      request("GET", `/budgets?${period}`),
      request("GET", `/transactions?${filters}`),
    ]);
    // Se a pessoa já trocou de mês, esta resposta está velha.
    if (current !== lastRefresh) return;

    // Excluir o último item de uma página deixaria a tela vazia: volta uma página.
    if (page.items.length === 0 && state.offset > 0) {
      state.offset = Math.max(0, state.offset - PAGE_SIZE);
      return await refresh();
    }
    Object.assign(state, { accounts, categories, budgets, total: page.total });
    drawSummary(report);
    drawAccounts();
    drawChart(report);
    drawBudgets();
    drawTransactions(page.items);
    drawControls();
  } catch (error) {
    if (current !== lastRefresh || handledExpiredSession(error)) return;
    showMessage(error.message, true);
  }
}

function drawSummary(report) {
  // Soma em centavos inteiros para não acumular erro de arredondamento.
  const cents = state.accounts.reduce((sum, a) => sum + Math.round(Number(a.balance) * 100), 0);
  $("#balance").textContent = formatMoney(cents / 100);
  $("#income").textContent = formatMoney(report.income);
  $("#expense").textContent = formatMoney(report.expense);
  $("#net").textContent = formatMoney(report.net);
}

function drawAccounts() {
  const items = state.accounts.map((account) =>
    element("li", {}, account.name, element("strong", { textContent: formatMoney(account.balance) })),
  );
  $("#accounts").replaceChildren(...(items.length ? items : [emptyItem("Nenhuma conta ainda.")]));
}

function emptyItem(text) {
  return element("li", { className: "empty", textContent: text });
}

function bar(share, className = "") {
  const fill = element("div", { className: `fill ${className}` });
  fill.style.width = `${Math.min(share, 1) * 100}%`;
  return element("div", { className: "track" }, fill);
}

function drawChart(report) {
  const expenses = report.by_category.filter((item) => item.kind === "expense");
  const largest = Math.max(...expenses.map((item) => Number(item.total)));
  const rows = expenses.map((item) => {
    const share = percent.format(Number(item.total) / Number(report.expense));
    return element(
      "li",
      { title: `${item.name}: ${formatMoney(item.total)}, ${share} das despesas` },
      element(
        "div",
        { className: "bar-label" },
        element("span", { textContent: item.name }),
        element("span", { textContent: `${formatMoney(item.total)} (${share})` }),
      ),
      bar(Number(item.total) / largest),
    );
  });
  $("#chart").replaceChildren(...(rows.length ? rows : [emptyItem("Nenhuma despesa neste mês.")]));
}

function budgetStatus(budget, share) {
  const remaining = Number(budget.remaining);
  if (remaining < 0) return ["critical", `✕ Estourou em ${formatMoney(-remaining)}`];
  if (share >= NEAR_LIMIT) return ["warning", `⚠ Restam ${formatMoney(remaining)}`];
  return ["", `Restam ${formatMoney(remaining)}`];
}

function drawBudgets() {
  const rows = state.budgets.map((budget) => {
    const share = Number(budget.spent) / Number(budget.amount);
    const [className, text] = budgetStatus(budget, share);
    const remove = element("button", { className: "link", textContent: "Remover" });
    remove.setAttribute("aria-label", `Remover o limite de ${budget.category_name}`);
    remove.onclick = () =>
      confirmDelete(`O limite de ${budget.category_name} será removido.`, `/budgets/${budget.id}`);
    return element(
      "li",
      {},
      element(
        "div",
        { className: "bar-label" },
        element("span", { textContent: budget.category_name }),
        element("span", {
          textContent: `${formatMoney(budget.spent)} de ${formatMoney(budget.amount)}`,
        }),
      ),
      bar(share, className),
      element("div", { className: "bar-label small" }, element("span", { textContent: text }), remove),
    );
  });
  $("#budgets").replaceChildren(...(rows.length ? rows : [emptyItem("Nenhum limite definido.")]));
}

function drawTransactions(items) {
  const accounts = new Map(state.accounts.map((account) => [account.id, account.name]));
  const categories = new Map(state.categories.map((category) => [category.id, category]));
  const rows = items.map((item) => {
    const category = categories.get(item.category_id);
    const isIncome = category?.kind === "income";
    const label = item.description || category?.name || "transação";
    const edit = element("button", { className: "link", textContent: "Editar" });
    edit.setAttribute("aria-label", `Editar ${label}`);
    edit.onclick = () => openTransaction(item);
    const remove = element("button", { className: "link", textContent: "Excluir" });
    remove.setAttribute("aria-label", `Excluir ${label}`);
    remove.onclick = () =>
      confirmDelete(
        `${label}, ${formatMoney(item.amount)}, em ${formatDate(item.occurred_on)}.`,
        `/transactions/${item.id}`,
      );
    return element(
      "tr",
      {},
      element("td", { textContent: formatDate(item.occurred_on) }),
      element("td", { className: "description", textContent: item.description || "—" }),
      element("td", { textContent: category?.name ?? "" }),
      element("td", { textContent: accounts.get(item.account_id) ?? "" }),
      element("td", {
        className: isIncome ? "number income" : "number",
        textContent: `${isIncome ? "+" : "−"} ${formatMoney(item.amount)}`,
      }),
      element("td", { className: "row-actions" }, edit, remove),
    );
  });
  if (!rows.length) {
    const cell = element("td", { colSpan: 6, className: "empty", textContent: "Nada por aqui." });
    rows.push(element("tr", {}, cell));
  }
  $("#transactions").replaceChildren(...rows);
}

function drawControls() {
  const label = new Date(state.year, state.month - 1).toLocaleDateString("pt-BR", {
    month: "long",
    year: "numeric",
  });
  $("#month-label").textContent = label;

  const first = state.total ? state.offset + 1 : 0;
  const last = Math.min(state.offset + PAGE_SIZE, state.total);
  $("#page-label").textContent = `${first}–${last} de ${state.total}`;
  $("#previous-page").disabled = state.offset === 0;
  $("#next-page").disabled = last >= state.total;

  const has = (kind) => state.categories.some((category) => category.kind === kind);
  const ready = state.accounts.length > 0 && state.categories.length > 0;
  $("#setup").hidden = ready;
  $("#new-transaction").disabled = !ready;
  $("#open-import").disabled = !(state.accounts.length && has("income") && has("expense"));
  $("#open-import").title = $("#open-import").disabled
    ? "Cadastre uma conta, uma categoria de receita e uma de despesa"
    : "";
  $("#open-budget").disabled = !has("expense");

  fillSelect($("#filters").account_id, state.accounts, "Todas");
  fillSelect($("#filters").category_id, state.categories, "Todas");
}

// Recria as opções sem perder a que estava escolhida.
function fillSelect(select, items, emptyLabel) {
  const selected = select.value;
  const options = items.map((item) => new Option(item.name, item.id));
  if (emptyLabel) options.unshift(new Option(emptyLabel, ""));
  select.replaceChildren(...options);
  if (options.some((option) => option.value === selected)) select.value = selected;
}

const categoriesOf = (kind) => state.categories.filter((category) => category.kind === kind);

// ---------- Janelas ----------

function openDialog(id) {
  const dialog = document.getElementById(id);
  dialog.querySelector(".error").textContent = "";
  dialog.showModal();
}

// Liga o envio de um formulário a uma ação. O erro aparece dentro da própria janela.
function onSubmit(id, action) {
  const dialog = document.getElementById(id);
  const form = dialog.querySelector("form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = form.querySelector(".buttons button:last-child");
    button.disabled = true; // evita gravar duas vezes com um clique duplo
    form.querySelector(".error").textContent = "";
    try {
      const message = await action(form);
      dialog.close();
      form.reset();
      showMessage(message);
      await refresh();
    } catch (error) {
      if (!handledExpiredSession(error)) form.querySelector(".error").textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
}

let editingId = null;

function openTransaction(item = null) {
  const form = $("#transaction-dialog form");
  form.reset();
  editingId = item?.id ?? null;
  $("#transaction-dialog h2").textContent = item ? "Editar transação" : "Nova transação";
  fillSelect(form.account_id, state.accounts);
  form.category_id.replaceChildren(
    ...[
      ["Despesas", "expense"],
      ["Receitas", "income"],
    ].map(([label, kind]) => {
      const options = categoriesOf(kind).map((category) => new Option(category.name, category.id));
      return element("optgroup", { label }, ...options);
    }),
  );
  if (item) {
    for (const name of ["category_id", "account_id", "amount", "occurred_on", "description"]) {
      form.elements[name].value = item[name];
    }
  } else {
    // Sugere hoje, ou o primeiro dia quando a tela mostra outro mês.
    const now = new Date();
    const isCurrent = now.getFullYear() === state.year && now.getMonth() + 1 === state.month;
    form.occurred_on.value = isoDate(state.year, state.month, isCurrent ? now.getDate() : 1);
  }
  openDialog("transaction-dialog");
}

onSubmit("transaction-dialog", async (form) => {
  const data = {
    account_id: Number(form.account_id.value),
    category_id: Number(form.category_id.value),
    amount: form.amount.value, // vai como texto para manter o valor exato
    occurred_on: form.occurred_on.value,
    description: form.description.value.trim(),
  };
  if (editingId === null) await request("POST", "/transactions", data);
  else await request("PUT", `/transactions/${editingId}`, data);
  return "Transação salva.";
});

onSubmit("import-dialog", async (form) => {
  const result = await request("POST", "/transactions/import", new FormData(form));
  return `Importação concluída: ${result.imported} novas, ${result.skipped} já existiam.`;
});

onSubmit("account-dialog", async (form) => {
  await request("POST", "/accounts", Object.fromEntries(new FormData(form)));
  return "Conta criada.";
});

onSubmit("category-dialog", async (form) => {
  await request("POST", "/categories", Object.fromEntries(new FormData(form)));
  return "Categoria criada.";
});

onSubmit("budget-dialog", async (form) => {
  const categoryId = Number(form.category_id.value);
  const amount = form.amount.value;
  const existing = state.budgets.find((budget) => budget.category_id === categoryId);
  if (existing) await request("PUT", `/budgets/${existing.id}`, { amount });
  else await request("POST", "/budgets", { category_id: categoryId, amount });
  return "Limite salvo.";
});

let deletePath = null;

function confirmDelete(text, path) {
  deletePath = path;
  $("#delete-text").textContent = text;
  openDialog("delete-dialog");
}

onSubmit("delete-dialog", async () => {
  await request("DELETE", deletePath);
  return "Excluído.";
});

// ---------- Botões ----------

$("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const error = form.querySelector(".error");
  const buttons = form.querySelectorAll("button");
  const email = form.email.value;
  const password = form.password.value;
  error.textContent = "";
  buttons.forEach((button) => (button.disabled = true));
  try {
    if (event.submitter?.value === "register") {
      await request("POST", "/auth/register", { email, password });
    }
    const credentials = new URLSearchParams({ username: email, password });
    session.start((await request("POST", "/auth/login", credentials)).access_token);
    form.reset();
    await openPanel();
  } catch (failure) {
    error.textContent = failure.message;
  } finally {
    buttons.forEach((button) => (button.disabled = false));
  }
});

function changeMonth(step) {
  const target = new Date(state.year, state.month - 1 + step);
  Object.assign(state, { year: target.getFullYear(), month: target.getMonth() + 1, offset: 0 });
  showMessage("");
  refresh();
}

function changePage(step) {
  state.offset += step * PAGE_SIZE;
  refresh();
}

$("#previous-month").onclick = () => changeMonth(-1);
$("#next-month").onclick = () => changeMonth(1);
$("#previous-page").onclick = () => changePage(-1);
$("#next-page").onclick = () => changePage(1);
$("#new-transaction").onclick = () => openTransaction();
// Recarregar limpa da memória os dados de quem saiu.
$("#logout").onclick = () => {
  session.end();
  location.reload();
};
$("#filters").onchange = () => {
  state.offset = 0;
  refresh();
};
$("#open-import").onclick = () => {
  const form = $("#import-dialog form");
  fillSelect(form.account_id, state.accounts);
  fillSelect(form.income_category_id, categoriesOf("income"));
  fillSelect(form.expense_category_id, categoriesOf("expense"));
  openDialog("import-dialog");
};
$("#open-budget").onclick = () => {
  fillSelect($("#budget-dialog form").category_id, categoriesOf("expense"));
  openDialog("budget-dialog");
};
document.querySelectorAll("[data-open]").forEach((button) => {
  button.onclick = () => openDialog(button.dataset.open);
});
document.querySelectorAll("[data-close]").forEach((button) => {
  button.onclick = () => button.closest("dialog").close();
});

if (session.token) openPanel();
else showLogin();
