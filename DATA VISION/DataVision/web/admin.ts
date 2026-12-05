export {};

type Value = string | number | boolean | null;
type Payload = Record<string, Value | Record<string, Value>[]>;
type Field = [string, string, ("number" | "decimal" | "boolean" | "scenario")?];
type Operation = { title: string; path: string; method?: string; fields: Field[] };
const byId = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const login = byId<HTMLFormElement>("growth-login");
const screen = byId("growth-admin");
const notice = byId("growth-admin-status");
const operation = byId<HTMLSelectElement>("growth-operation");
const operationForm = byId<HTMLFormElement>("growth-operation-form");
const settingsForm = byId<HTMLFormElement>("growth-settings");
const importForm = byId<HTMLFormElement>("growth-import");
const resource = byId<HTMLSelectElement>("growth-resource");
let token = "";
let page = 1;
let busy = false;

const productFields: Field[] = [
  ["name", "Nome"], ["category_id", "ID da categoria", "number"], ["brand", "Marca"],
  ["description", "Descrição"], ["cost_price", "Custo (R$)", "decimal"],
  ["sale_price", "Preço (R$)", "decimal"], ["minimum_stock", "Estoque mínimo", "number"],
];
const operations: Operation[] = [
  { title: "Cadastrar produto", path: "products", fields: [["sku", "SKU"], ...productFields, ["quantity", "Estoque inicial", "number"]] },
  { title: "Editar produto ou preço", path: "products", method: "PATCH",
    fields: [["id", "ID do produto", "number"], ...productFields, ["active", "Ativo", "boolean"]] },
  { title: "Cadastrar categoria", path: "categories", fields: [["name", "Nome"], ["description", "Descrição"]] },
  { title: "Editar categoria", path: "categories", method: "PATCH", fields: [["id", "ID da categoria", "number"], ["name", "Nome"], ["description", "Descrição"]] },
  { title: "Cadastrar vendedor", path: "sellers", fields: [["code", "Código"], ["name", "Nome"], ["department", "Departamento"]] },
  { title: "Registrar venda", path: "sales", fields: [
    ["reference", "Referência única da venda"], ["seller_id", "ID do vendedor", "number"],
    ["product_id", "ID do produto", "number"], ["quantity", "Quantidade", "number"],
    ["discount", "Desconto (R$)", "decimal"], ["payment_method", "Pagamento"],
  ] },
  { title: "Repor estoque", path: "inventory/movements", fields: [["product_id", "ID do produto", "number"], ["quantity", "Quantidade", "number"]] },
];
const settingsFields: Field[] = [
  ["interval_minutes", "Intervalo em minutos", "number"], ["min_new_products", "Mínimo de produtos", "number"],
  ["max_new_products", "Máximo de produtos", "number"], ["min_new_sales", "Mínimo de vendas", "number"],
  ["max_new_sales", "Máximo de vendas", "number"], ["max_total_products", "Limite de produtos", "number"],
  ["max_records_per_run", "Limite de operações por lote", "number"],
  ["stock_replenishment_probability", "Probabilidade de reposição (0 a 1)", "decimal"],
  ["price_update_probability", "Probabilidade de mudança de preço (0 a 1)", "decimal"],
  ["demand_multiplier", "Multiplicador de demanda (0 a 4)", "decimal"],
  ["supply_multiplier", "Multiplicador de reposição (0 a 4)", "decimal"],
  ["promotion_discount_percent", "Desconto % (vazio usa o cenário)", "number"], ["scenario", "Cenário", "scenario"],
];
const scenarios = [
  ["normal", "Crescimento normal"], ["alta_demanda", "Alta demanda"], ["black_friday", "Black Friday"],
  ["natal", "Natal"], ["queda", "Queda de vendas"], ["lancamento", "Lançamento"], ["escassez", "Escassez"],
  ["promocoes", "Promoções"], ["expansao", "Expansão do catálogo"],
];
const resources = [
  ["products", "Produtos"], ["categories", "Categorias"], ["sellers", "Vendedores"], ["sales", "Vendas"],
  ["inventory", "Estoque"], ["inventory/movements", "Movimentações"], ["price-history", "Histórico de preços"],
  ["simulation/logs", "Logs da simulação"], ["historical/imports", "Importações históricas"],
];
const titles: Record<string, string> = {
  id: "ID", sku: "SKU", name: "Nome", category_id: "ID da categoria", code: "Código",
  cost_price: "Custo", sale_price: "Preço", active: "Ativo", quantity: "Quantidade",
  product_id: "ID do produto", minimum_stock: "Estoque mínimo", seller_id: "ID do vendedor",
  reference: "Referência", sale_date: "Data da venda", source: "Origem", scenario: "Cenário",
  movement_type: "Movimento", previous_price: "Preço anterior", new_price: "Novo preço",
  execution_date: "Execução", execution_status: "Status", generated_products: "Produtos gerados",
  generated_sales: "Vendas geradas", error_message: "Erro", namespace: "Origem",
};

function node<K extends keyof HTMLElementTagNameMap>(tag: K, content = "") {
  const item = document.createElement(tag);
  item.textContent = content;
  return item;
}

async function request<T>(path: string, method = "GET", payload?: Payload | File): Promise<T> {
  const headers: Record<string, string> = { Authorization: "Bearer " + token };
  if (payload) headers["Content-Type"] = payload instanceof File ? "application/octet-stream" : "application/json";
  const response = await fetch("/api/" + path, {
    method, headers, body: payload instanceof File ? payload : payload ? JSON.stringify(payload) : undefined,
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error ?? data.error_message ?? "Operação indisponível.");
  return data as T;
}

function buildForm(form: HTMLFormElement, fields: Field[], title: string, values: Record<string, Value> = {}) {
  const controls = fields.map(([key, label, kind]) => {
    const wrapper = node("label", label);
    let input: HTMLInputElement | HTMLSelectElement;
    if (kind === "boolean" || kind === "scenario") {
      input = node("select");
      const options = kind === "boolean" ? [["", "Manter"], ["true", "Sim"], ["false", "Não"]] : scenarios;
      for (const [value, name] of options) input.append(new Option(name, value));
    } else {
      input = node("input");
      input.type = kind ? "number" : "text";
      if (kind) {
        input.step = kind === "number" ? "1" : "0.01";
        input.min = "0";
      }
      input.required = key === "id" || key === "reference";
    }
    input.name = key;
    if (values[key] != null) input.value = String(values[key]);
    wrapper.append(input);
    return wrapper;
  });
  const submit = node("button", title);
  submit.className = "primary";
  form.replaceChildren(...controls, submit);
}

function formValues(form: HTMLFormElement, fields: Field[]): Record<string, Value> {
  const data = new FormData(form);
  return Object.fromEntries(fields.flatMap(([key, , kind]) => {
    const value = data.get(key);
    if (typeof value !== "string" || !value.trim()) return [];
    return [[key, kind === "number" || (kind === "decimal" && form === settingsForm) ? Number(value)
      : kind === "boolean" ? value === "true" : value]];
  }));
}

interface Health {
  settings: Record<string, Value>;
  schedulerOnline: boolean;
  nextRun: string | null;
  lastAutomaticRun: string | null;
  databaseBytes: number;
  counts: Record<string, number>;
  generatedSales: number;
  failures: number;
  averageQueryMs: number | null;
  averageGenerationSeconds: number | null;
  dailyGrowth: { date: string; sales: number }[];
  alerts: string[];
}

async function health(loadSettings = false) {
  const data = await request<Health>("simulation/status");
  const formatTime = (stamp: string | null) => stamp ? new Date(stamp).toLocaleString("pt-BR") : "—";
  const state = data.settings.enabled ? data.schedulerOnline ? "Ativo" : "Sem sinal" : "Pausado";
  byId<HTMLButtonElement>("growth-enable").disabled = data.settings.enabled === true;
  byId<HTMLButtonElement>("growth-stop").disabled = data.settings.enabled !== true;
  const alerts = node("ul");
  alerts.append(...data.alerts.map(alert => node("li", alert)));
  const counts = data.counts;
  const daily = data.dailyGrowth.slice(0, 7).map(item => item.date + ": " + item.sales).join(" · ");
  byId("growth-health").replaceChildren(
    node("div", "Agendador: " + state + " · Última execução: " + formatTime(data.lastAutomaticRun) + " · Próxima: " + formatTime(data.nextRun)),
    node("div", "Produtos: " + counts.products + " · Vendas: " + counts.sales + " · Simuladas: " + data.generatedSales + " · Falhas: " + data.failures),
    node("div", "Banco: " + (data.databaseBytes / 1048576).toFixed(2) + " MB · Consulta média: " +
      (data.averageQueryMs ?? "—") + " ms · Lote médio: " + (data.averageGenerationSeconds ?? "—") + " s"),
    ...(daily ? [node("div", "Vendas por dia de registro (UTC): " + daily)] : []),
    ...(data.alerts.length ? [alerts] : []),
  );
  if (loadSettings) buildForm(settingsForm, settingsFields, "Salvar parâmetros", data.settings);
}

async function records() {
  const data = await request<{ items: Record<string, Value>[]; total: number; limit: number }>(resource.value + "?page=" + page);
  const table = node("table");
  const header = table.createTHead().insertRow();
  const keys = Object.keys(data.items[0] ?? {}).filter(key => key in titles);
  for (const key of keys) {
    const cell = node("th", titles[key]);
    cell.scope = "col";
    header.append(cell);
  }
  const tbody = table.createTBody();
  for (const row of data.items) {
    const line = tbody.insertRow();
    for (const key of keys) {
      const value = row[key];
      line.insertCell().textContent = typeof value === "boolean" ? value ? "Sim" : "Não" : String(value ?? "—");
    }
  }
  byId("growth-records").replaceChildren(data.items.length ? table : node("p", "Sem registros neste recurso."));
  const pages = Math.max(1, Math.ceil(data.total / data.limit));
  byId("growth-page").textContent = "Página " + page + " de " + pages;
  byId<HTMLButtonElement>("growth-previous").disabled = page <= 1;
  byId<HTMLButtonElement>("growth-next").disabled = page >= pages;
  byId<HTMLButtonElement>("growth-record-open").disabled = !["products", "sales", "historical/imports"].includes(resource.value);
}

async function action(work: () => Promise<void>) {
  if (busy) return;
  busy = true;
  notice.textContent = "Processando…";
  try {
    await work();
    if (notice.textContent === "Processando…") notice.textContent = "";
  } catch (error) {
    notice.textContent = error instanceof Error ? error.message : "Não foi possível concluir a operação.";
  } finally {
    busy = false;
  }
}

async function changed() {
  window.dispatchEvent(new Event("growth-changed"));
  await health();
  await records();
}

for (const [key, label] of resources) resource.append(new Option(label, key));
operations.forEach((item, index) => operation.append(new Option(item.title, String(index))));
function showOperation() {
  const config = operations[Number(operation.value)];
  buildForm(operationForm, config.fields, config.title);
}
operation.onchange = showOperation;
showOperation();

login.onsubmit = event => {
  event.preventDefault();
  void action(async () => {
    token = String(new FormData(login).get("token")).trim();
    login.reset();
    try { await health(true); } catch (error) { token = ""; throw error; }
    screen.hidden = false;
    login.hidden = true;
    byId("growth-run").focus();
    await records();
  });
};
byId("growth-signout").onclick = () => {
  if (busy) return;
  token = "";
  screen.hidden = true;
  login.hidden = false;
  notice.textContent = "";
  byId("growth-records").replaceChildren();
  login.querySelector("input")?.focus();
};

for (const [id, verb] of [["growth-run", "run"], ["growth-enable", "start"], ["growth-stop", "stop"]]) {
  byId(id).onclick = () => void action(async () => {
    const payload: Payload = verb === "run" ? { reference: crypto.randomUUID() } : {};
    const result = await request<Record<string, Value>>("simulation/" + verb, "POST", payload);
    await changed();
    notice.textContent = verb === "run" ? "Lote concluído. Produtos: " + result.generated_products + " · Vendas: " + result.generated_sales
      : verb === "start" ? "Agendamento ativado." : "Agendamento pausado.";
  });
}

operationForm.onsubmit = event => {
  event.preventDefault();
  void action(async () => {
    const config = operations[Number(operation.value)];
    const values = formValues(operationForm, config.fields);
    let path = config.path;
    if (config.method === "PATCH") {
      path += "/" + values.id;
      delete values.id;
    }
    let payload: Payload = values;
    if (path === "sales") {
      const { product_id, quantity, discount, ...sale } = values;
      payload = { ...sale, items: [{ product_id, quantity, discount: discount ?? 0 }] };
    }
    const result = await request<{ id: number }>(path, config.method ?? "POST", payload);
    operationForm.reset();
    await changed();
    notice.textContent = path === "sales" ? "Venda " + result.id + " registrada." : "Registro " + result.id + " salvo.";
  });
};

settingsForm.onsubmit = event => {
  event.preventDefault();
  void action(async () => {
    const values = formValues(settingsForm, settingsFields);
    await request("simulation/settings", "PATCH", { promotion_discount_percent: null, ...values });
    await health(true);
    notice.textContent = "Parâmetros salvos.";
  });
};

importForm.onsubmit = event => {
  event.preventDefault();
  void action(async () => {
    const values = new FormData(importForm);
    const file = values.get("file");
    if (!(file instanceof File)) return;
    const params = new URLSearchParams({ name: file.name, namespace: String(values.get("namespace")) });
    const result = await request<{ imported: number; rejected: number; reused?: boolean }>("historical/imports?" + params, "POST", file);
    await changed();
    notice.textContent = result.reused ? "Este histórico já foi importado."
      : result.imported + " registros importados e " + result.rejected + " pendências.";
  });
};

resource.onchange = () => void action(async () => { page = 1; await records(); });
byId("growth-previous").onclick = () => void action(async () => { page = Math.max(1, page - 1); await records(); });
byId("growth-next").onclick = () => void action(async () => { page++; await records(); });
byId("growth-record-open").onclick = () => void action(async () => {
  const id = byId<HTMLInputElement>("growth-record").valueAsNumber;
  if (!Number.isInteger(id) || id < 1) throw new Error("Informe o ID do registro.");
  const result = await request<unknown>(resource.value + "/" + id);
  const detail = node("pre", JSON.stringify(result, null, 2));
  detail.className = "growth-details";
  byId("growth-records").replaceChildren(detail);
});

window.setInterval(() => {
  if (screen.hidden || document.hidden || busy) return;
  void action(async () => {
    await health();
    if (resource.value === "simulation/logs" && page === 1) await records();
  });
}, 30_000);
