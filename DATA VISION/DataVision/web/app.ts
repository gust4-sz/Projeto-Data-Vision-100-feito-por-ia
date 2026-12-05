export {};

type Dimension = "categoria" | "produto" | "vendedor";
type Row = Record<string, string | number | null>;
interface Base {
  filters: Record<Dimension, string[]>;
  start: string;
  end: string;
  sourceRows: number;
  validRows: number;
  issues: number;
  costs: boolean;
  units: boolean;
  revision?: number;
  extraFilters?: Record<"scenario" | "payment", string[]>;
}
interface Analysis {
  count: number;
  rowCount?: number;
  page: number;
  sales: Row[];
  metrics: Row;
  groups: Partial<Record<"mensal" | "categorias" | "produtos" | "vendedores" | "produtosMenosVendidos", Row[]>>;
  costs?: boolean;
  updatedAt?: string;
  comparison?: { start: string; end: string; metrics: Record<string, { previous: number | null; growthPct: number | null }> };
  growth?: { stock: number; critical: number; products: number; salesToday: number };
}
interface Preview {
  columns: string[];
  fields: Record<string, string>;
  mapping: Record<string, string>;
}

const dimensions: Dimension[] = ["categoria", "produto", "vendedor"];
const pageSize = 25;
const currency = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const integer = new Intl.NumberFormat("pt-BR");
const percentage = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });
const selectBase = get<HTMLSelectElement>("base");
const start = get<HTMLInputElement>("start");
const end = get<HTMLInputElement>("end");
const status = get("status");
const chart = get<HTMLCanvasElement>("chart");
const dialog = get<HTMLDialogElement>("import-dialog");
const form = get<HTMLFormElement>("import-form");
const fileInput = get<HTMLInputElement>("file");
const mappingContainer = get("mapping");
const submit = get<HTMLButtonElement>("import-submit");
const importStatus = get("import-status");
let base: Base | undefined;
let token = "";
let currentPage = 1;
let requestVersion = 0;
let drawRows: Row[] = [];
let chartCosts = false;
let polling = false;
let displayedGrowthRevision: number | undefined;

function get<T extends HTMLElement = HTMLElement>(id: string): T {
  const node = document.getElementById(id);
  if (!node) throw new Error("Elemento ausente: " + id);
  return node as T;
}

function element<K extends keyof HTMLElementTagNameMap>(tag: K, text = ""): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

function metricIcon(name: string) {
  const namespace = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(namespace, "svg");
  const use = document.createElementNS(namespace, "use");
  svg.classList.add("icon");
  svg.setAttribute("aria-hidden", "true");
  use.setAttribute("href", `#i-${name}`);
  svg.append(use);
  const wrapper = element("span");
  wrapper.className = "metric-icon";
  wrapper.append(svg);
  return wrapper;
}

async function api<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.error ?? "Não foi possível consultar o DataVision.");
  }
  return response.json() as Promise<T>;
}

function message(error: unknown): string {
  return error instanceof Error ? error.message : "Ocorreu um erro inesperado.";
}

function announce(text = "") {
  status.textContent = text;
  status.hidden = !text;
}

function query() {
  const params = new URLSearchParams();
  for (const key of ["start", "end", ...dimensions]) {
    const value = get<HTMLInputElement | HTMLSelectElement>(key).value;
    if (value) params.set(key, value);
  }
  const source = get<HTMLSelectElement>("sale-source").value;
  if (token === "growth" && source) params.set("source", source);
  if (token === "growth") {
    for (const key of ["scenario", "payment"]) {
      const value = get<HTMLSelectElement>(`sale-${key}`).value;
      if (value) params.set(key, value);
    }
  }
  if (start.value && end.value && get<HTMLInputElement>("compare-period").checked) params.set("compare", "previous");
  return params;
}

function showBase(id: string, info: Base) {
  get("startup").hidden = true;
  token = id;
  base = info;
  displayedGrowthRevision = undefined;
  selectBase.value = id;
  get("source-filter").hidden = id !== "growth";
  get<HTMLSelectElement>("sale-source").value = "";
  get<HTMLInputElement>("compare-period").checked = false;
  get("period-comparison").hidden = true;
  get("growth-updated").hidden = id !== "growth";
  get("growth-updated").textContent = "";
  get("growth-low-panel").hidden = true;
  start.value = info.start;
  end.value = info.end;
  replaceChoices(info, false);
  updateQuality(info);
  void refresh();
}

function replaceChoices(info: Base, preserve: boolean) {
  const filters: [string, string[]][] = dimensions.map(key => [key, info.filters[key]]);
  for (const key of ["scenario", "payment"] as const) {
    const values = info.extraFilters?.[key] ?? [];
    get(`${key}-filter`).hidden = !values.length;
    filters.push([`sale-${key}`, values]);
  }
  for (const [key, values] of filters) {
    const select = get<HTMLSelectElement>(key);
    const selected = select.value;
    const choices = document.createDocumentFragment();
    choices.append(new Option("Todos", ""));
    for (const value of values) choices.append(new Option(key === "sale-scenario" ? value.replaceAll("_", " ") : value, value));
    select.replaceChildren(choices);
    if (preserve && values.includes(selected)) select.value = selected;
  }
}

function updateQuality(info: Base) {
  const duplicates = info.sourceRows - info.validRows - info.issues;
  get("quality").textContent = [
    `${integer.format(info.validRows)} vendas válidas`,
    `${integer.format(info.issues)} pendências`,
    ...(duplicates ? [`${integer.format(duplicates)} duplicatas removidas`] : []),
  ].join(" · ");
  const issues = get<HTMLAnchorElement>("issues");
  issues.hidden = !info.issues;
  issues.href = `/api/bases/${token}/export/pendencias`;
}

async function loadBase(id: string) {
  const version = ++requestVersion;
  announce("Carregando base de vendas…");
  try {
    const info = await api<Base>(`/api/bases/${id}`);
    if (version === requestVersion) showBase(id, info);
  } catch (error) {
    if (version === requestVersion) {
      selectBase.value = token || "demo";
      announce(message(error));
    }
  }
}

async function refresh(page = 1, background = false) {
  if (!base || selectBase.value !== token) return;
  const version = ++requestVersion;
  if (!background) {
    for (const id of ["csv", "xlsx"]) get(id).hidden = true;
    for (const id of ["previous", "next"]) get<HTMLButtonElement>(id).disabled = true;
  }
  if (start.value && end.value && start.value > end.value) {
    announce("Escolha uma data inicial anterior ou igual à data final.");
    return;
  }
  const params = query();
  params.set("page", String(page));
  if (!background) announce("Atualizando indicadores…");
  try {
    const analysis = await api<Analysis>(`/api/bases/${token}/analise?${params}`);
    if (version === requestVersion) {
      render(analysis, base);
      if (token === "growth") displayedGrowthRevision = base.revision;
      announce(analysis.count ? "" : "Nenhuma venda corresponde a este recorte.");
    }
  } catch (error) {
    if (version === requestVersion) announce(message(error));
  }
}

function format(value: Row[string] | undefined, formatter: Intl.NumberFormat) {
  return typeof value === "number" ? formatter.format(value) : "—";
}

function render(data: Analysis, info: Base) {
  renderComparison(data.comparison);
  const showCosts = data.costs ?? info.costs;
  const metricList: [string, string, string, string?][] = [
    ["Receita total", format(data.metrics.faturamento_total, currency), "money", "featured"],
    ["Vendas", integer.format(data.count), "bag"],
    ["Ticket médio", format(data.metrics.ticket_medio, currency), "ticket"],
  ];
  if (info.units) metricList.push(["Unidades vendidas", format(data.metrics.unidades_vendidas, integer), "box"]);
  if (showCosts) {
    metricList.push(
      ["Custo total", format(data.metrics.custo_total, currency), "money", "secondary"],
      ["Lucro bruto", format(data.metrics.lucro_bruto, currency), "chart", "secondary"],
      ["Margem bruta", typeof data.metrics.margem_lucro_pct === "number"
        ? percentage.format(data.metrics.margem_lucro_pct) + "%" : "—", "percent", "secondary"],
    );
  }
  if (data.growth) {
    const { stock, critical, products, salesToday } = data.growth;
    metricList.push(["Estoque disponível", integer.format(stock), "box", "secondary"],
                    ["Produtos em estoque crítico", integer.format(critical), "box", "secondary"],
                    ["Produtos cadastrados", integer.format(products), "grid", "secondary"]);
    const stamp = new Date(data.updatedAt ?? "");
    get("growth-updated").textContent = `Última atualização: ${stamp.toLocaleString("pt-BR")} · ${salesToday} vendas registradas hoje (UTC). A base pode conter simulações.`;
    get("growth-updated").hidden = false;
    get("growth-low-panel").hidden = false;
    ranking("growth-low-products", data.groups.produtosMenosVendidos ?? [], "produto", "unidades_vendidas", integer);
  }
  const metrics = get("metrics");
  metrics.classList.toggle("without-units", !info.units);
  metrics.replaceChildren(...metricList.map(([label, value, icon, emphasis]) => {
    const card = element("article");
    card.className = "metric";
    if (emphasis) card.classList.add(emphasis);
    const heading = element("div");
    heading.className = "metric-label";
    heading.append(metricIcon(icon), element("span", label));
    card.append(heading, element("strong", value));
    return card;
  }));

  drawRows = data.groups.mensal ?? [];
  chartCosts = showCosts;
  drawChart(drawRows, chartCosts);
  const monthly: Column[] = [["mes", "Mês"], ["faturamento", "Faturamento", currency]];
  if (showCosts) monthly.push(["custo_total", "Custo", currency], ["lucro_bruto", "Lucro", currency]);
  table("monthly", drawRows, monthly);

  get("category-label").textContent = showCosts ? "Ordenadas por lucro bruto" : "Ordenadas por faturamento";
  get("product-label").textContent = info.units ? "Ordenados por unidades vendidas" : "Ordenados por faturamento";
  ranking("categories", data.groups.categorias ?? [], "categoria", showCosts ? "lucro_bruto" : "faturamento", currency);
  ranking("products", data.groups.produtos ?? [], "produto", info.units ? "unidades_vendidas" : "faturamento", info.units ? integer : currency);
  ranking("sellers", data.groups.vendedores ?? [], "vendedor", "faturamento", currency);

  const columns: Column[] = [
    ["id_venda", "Venda"], ["data", "Data"], ["produto", "Produto"],
    ["categoria", "Categoria"], ["vendedor", "Vendedor"], ["faturamento", "Faturamento", currency],
  ];
  if (info.units) columns.push(["quantidade", "Unidades", integer]);
  if (showCosts) columns.push(["custo_total", "Custo", currency], ["lucro_bruto", "Lucro", currency]);
  if (data.growth) columns.push(["origem", "Origem"], ["cenario", "Cenário"]);
  table("sales-table", data.sales, columns);
  get("count").textContent = data.growth
    ? `${integer.format(data.count)} vendas · ${integer.format(data.rowCount ?? data.count)} itens`
    : `${integer.format(data.count)} registros`;
  currentPage = data.page;
  const pages = Math.max(1, Math.ceil((data.rowCount ?? data.count) / pageSize));
  get("page").textContent = `Página ${currentPage} de ${pages}`;
  get<HTMLButtonElement>("previous").disabled = currentPage <= 1;
  get<HTMLButtonElement>("next").disabled = currentPage >= pages;
  for (const kind of ["csv", "xlsx"]) {
    const link = get<HTMLAnchorElement>(kind);
    link.href = `/api/bases/${token}/export/${kind}?${query()}`;
    link.hidden = !data.count;
  }
}

function renderComparison(comparison: Analysis["comparison"]) {
  get("period-comparison").hidden = !comparison;
  if (!comparison) return;
  const readable = (value: string) => value.split("-").reverse().join("/");
  get("comparison-range").textContent = `${readable(comparison.start)} a ${readable(comparison.end)}`;
  const labels = { revenue: "Receita", sales: "Vendas", units: "Unidades vendidas" };
  const rows = Object.entries(labels).map(([key, label]) => {
    const metric = comparison.metrics[key];
    const row = element("tr");
    const change = metric.growthPct === null ? "—" : `${percentage.format(metric.growthPct)}%`;
    row.append(element("td", label), element("td", format(metric.previous, key === "revenue" ? currency : integer)), element("td", change));
    return row;
  });
  get("comparison-rows").replaceChildren(...rows);
}

type Column = [key: string, title: string, formatter?: Intl.NumberFormat];

function table(id: string, rows: Row[], columns: Column[]) {
  const container = get(id);
  if (!rows.length) {
    container.replaceChildren(element("p", "Sem registros no período."));
    return;
  }
  const grid = element("table");
  const header = grid.createTHead().insertRow();
  for (const [, title, formatter] of columns) {
    const cell = element("th", title);
    cell.scope = "col";
    if (formatter) cell.classList.add("numeric");
    header.append(cell);
  }
  const body = grid.createTBody();
  for (const row of rows) {
    const line = body.insertRow();
    for (const [key, , formatter] of columns) {
      const value = row[key];
      const cell = line.insertCell();
      if (formatter) cell.classList.add("numeric");
      cell.textContent = formatter ? format(value, formatter)
        : key === "data" ? String(value).slice(0, 10).split("-").reverse().join("/")
        : String(value ?? "—");
    }
  }
  container.replaceChildren(grid);
}

function ranking(id: string, rows: Row[], dimension: Dimension, metric: string, formatter: Intl.NumberFormat) {
  const maximum = Math.max(1, ...rows.map(row => Math.abs(Number(row[metric]))));
  get(id).replaceChildren(...(rows.length ? rows.map(row => {
    const name = String(row[dimension]);
    const bar = element("meter");
    bar.max = maximum;
    bar.value = Math.abs(Number(row[metric]));
    bar.hidden = Number(row[metric]) < 0;
    bar.setAttribute("aria-hidden", "true");
    const button = element("button", name);
    button.type = "button";
    button.title = `Filtrar por ${name}`;
    button.onclick = () => {
      get<HTMLSelectElement>(dimension).value = name;
      void refresh();
    };
    const item = element("div");
    item.className = "rank";
    item.append(button, element("span", format(row[metric], formatter)), bar);
    return item;
  }) : [element("p", "Sem dados no período.")]));
}

function drawChart(rows: Row[], costs: boolean) {
  chart.hidden = !rows.length;
  const context = chart.getContext("2d");
  if (!context) return;
  const width = chart.clientWidth;
  const height = chart.clientHeight;
  const scale = window.devicePixelRatio || 1;
  chart.width = width * scale;
  chart.height = height * scale;
  context.scale(scale, scale);
  context.font = "12px system-ui";
  const legend = get("legend");
  if (!rows.length || !width) {
    legend.textContent = "Sem dados no período.";
    return;
  }
  const styles = getComputedStyle(chart);
  const color = (token: string) => styles.getPropertyValue(token).trim();
  const series = [{ key: "faturamento", label: "Faturamento", color: color("--chart-revenue"), dashed: false }];
  if (costs) series.push({ key: "custo_total", label: "Custos", color: color("--chart-cost"), dashed: true });
  legend.replaceChildren(...series.map(item => {
    const label = element("span", item.label);
    label.className = item.dashed ? "legend-item cost" : "legend-item";
    return label;
  }));
  const maximum = rows.reduce((top, row) => Math.max(top, Number(row.faturamento), Number(row.custo_total ?? 0)), 1);
  const padding = 65;
  const plotWidth = Math.max(1, width - padding - 24);
  const bottom = height - 28;
  const x = (index: number) => rows.length === 1 ? padding + plotWidth / 2 : padding + plotWidth * index / (rows.length - 1);
  const y = (fraction: number) => bottom - fraction * (bottom - 12);
  const compact = new Intl.NumberFormat("pt-BR", { notation: "compact", maximumFractionDigits: 1 });
  context.fillStyle = color("--text-secondary");
  context.strokeStyle = color("--chart-grid");
  for (let tick = 0; tick <= 4; tick++) {
    const level = y(tick / 4);
    context.beginPath();
    context.moveTo(padding, level);
    context.lineTo(width - 24, level);
    context.stroke();
    context.fillText("R$ " + compact.format(maximum * (tick / 4)), 0, level + 4, padding - 5);
  }
  context.textAlign = "center";
  const step = Math.max(1, Math.ceil(rows.length / Math.max(1, Math.floor(plotWidth / 57))));
  rows.forEach((row, index) => {
    if (index % step === 0) context.fillText(String(row.mes).split("-").reverse().join("/"), x(index), height - 7);
  });
  for (const item of series) {
    const { key, color: stroke, dashed } = item;
    context.strokeStyle = stroke;
    context.fillStyle = stroke;
    context.lineWidth = 2.5;
    context.lineJoin = "round";
    context.setLineDash(dashed ? [6, 4] : []);
    context.beginPath();
    rows.forEach((row, index) => {
      const level = y(Number(row[key]) / maximum);
      if (index === 0) context.moveTo(x(index), level);
      else context.lineTo(x(index), level);
    });
    context.stroke();
    if (!dashed && rows.length > 1) {
      const fill = context.createLinearGradient(0, 0, 0, bottom);
      fill.addColorStop(0, color("--chart-fill"));
      fill.addColorStop(1, "transparent");
      context.lineTo(x(rows.length - 1), bottom);
      context.lineTo(x(0), bottom);
      context.closePath();
      context.fillStyle = fill;
      context.fill();
      context.fillStyle = stroke;
    }
    if (rows.length <= 16) rows.forEach((row, index) => {
      context.beginPath();
      context.arc(x(index), y(Number(row[key]) / maximum), 3, 0, 2 * Math.PI);
      context.fill();
    });
  }
}

function resetImport() {
  mappingContainer.replaceChildren();
  importStatus.textContent = "";
  submit.textContent = "Ler colunas";
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  const file = fileInput.files?.[0];
  if (!file) return;
  const mappings = [...mappingContainer.querySelectorAll("select")];
  const params = new URLSearchParams({ name: file.name });
  const options = { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file };
  if (mappings.length) params.set("mapping", JSON.stringify(Object.fromEntries(mappings.map(field => [field.name, field.value]))));
  else params.set("preview", "1");
  submit.disabled = true;
  fileInput.disabled = true;
  get<HTMLButtonElement>("cancel").disabled = true;
  importStatus.textContent = "Lendo o arquivo…";
  try {
    if (!mappings.length) {
      const preview = await api<Preview>(`/api/import?${params}`, options);
      const fields = Object.entries(preview.fields).map(([key, title]) => {
        const label = element("label", title);
        const select = element("select");
        select.name = key;
        select.append(new Option("Não usar", "— Não usar —"), ...preview.columns.map(column => new Option(column, column)));
        select.value = preview.mapping[key];
        label.append(select);
        return label;
      });
      mappingContainer.replaceChildren(...fields);
      importStatus.textContent = "Confira as associações de colunas antes de importar.";
      submit.textContent = "Importar base";
      mappingContainer.querySelector("select")?.focus();
    } else {
      const info = await api<Base & { token: string }>(`/api/import?${params}`, options);
      const option = new Option(file.name, info.token);
      selectBase.append(option);
      showBase(info.token, info);
      dialog.close();
    }
  } catch (error) {
    importStatus.textContent = message(error);
  } finally {
    submit.disabled = false;
    fileInput.disabled = false;
    get<HTMLButtonElement>("cancel").disabled = false;
  }
});

dialog.addEventListener("cancel", event => { if (submit.disabled) event.preventDefault(); });
fileInput.addEventListener("change", resetImport);
get("import-open").onclick = () => { form.reset(); resetImport(); dialog.showModal(); };
get("cancel").onclick = () => dialog.close();
selectBase.onchange = () => void loadBase(selectBase.value);
get("filters").addEventListener("change", () => void refresh());
get("filters").addEventListener("submit", event => event.preventDefault());
get("reset").onclick = () => { if (base) showBase(token, base); };
get("previous").onclick = () => void refresh(currentPage - 1);
get("next").onclick = () => void refresh(currentPage + 1);
window.addEventListener("resize", () => { if (base) drawChart(drawRows, chartCosts); });

async function pollGrowth() {
  if (token !== "growth" || selectBase.value !== token || document.hidden || polling || !base) return;
  if (get("filters").contains(document.activeElement)) return;
  polling = true;
  const version = requestVersion;
  try {
    const previousRevision = displayedGrowthRevision;
    const info = await api<Base | { unchanged: true }>(`/api/bases/growth?revision=${previousRevision ?? ""}`);
    if (version !== requestVersion || get("filters").contains(document.activeElement)) return;
    if ("unchanged" in info) return;
    if (start.value === base.start) start.value = info.start;
    if (end.value === base.end) end.value = info.end;
    replaceChoices(info, true);
    base = info;
    updateQuality(info);
    await refresh(currentPage, true);
  } catch (error) {
    if (version === requestVersion) announce(message(error));
  } finally {
    polling = false;
  }
}
window.setInterval(() => void pollGrowth(), 30_000);
window.addEventListener("growth-changed", () => void pollGrowth());
function highlightSection() {
  const hash = window.location.hash || "#visao";
  document.querySelectorAll(".sidebar nav a").forEach(link => {
    if (link.getAttribute("href") === hash) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  });
}
window.addEventListener("hashchange", highlightSection);
highlightSection();
void loadBase(selectBase.value);
void api<{ dataset_id: string; nome: string }[]>("/api/bases").then(saved => {
  for (const item of saved) {
    if (![...selectBase.options].some(option => option.value === item.dataset_id)) {
      selectBase.append(new Option(item.nome, item.dataset_id));
    }
  }
}).catch(error => { get("quality").textContent = message(error); });
