"""Interface HTTP do DataVision e integração com o motor de BI."""
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import ClientDisconnect
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

from security.file_security import LIMITE_UPLOAD_BYTES
from .data_cleaner import COLUNAS_OBRIGATORIAS, processar_dados
from .data_loader import carregar_dados, carregar_upload_bruto
from .data_mapping import CAMPOS_EXIBICAO, IGNORAR_COLUNA, mapear_para_vendas, sugerir_mapeamento
from .database import consultar_base, consultar_bases, consultar_metadados_base, consultar_pendencias_base, salvar_base
from .export_safety import proteger_dados_para_planilha
from .growth.api import routes as growth_routes
from .periods import comparison, date_bounds, previous_period
from .reports import gerar_excel_em_memoria
from .sales_analysis import analisar_vendas


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DIMENSIONS = ("categoria", "produto", "vendedor")
PAGE_SIZE = 25


@dataclass(frozen=True)
class Base:
    sales: pd.DataFrame
    issues: pd.DataFrame
    source_rows: int
    costs: bool = True
    units: bool = True


def prepare(raw, mapping=None):
    sales, costs, units = raw, True, True
    if mapping is not None:
        sales, costs, units = mapear_para_vendas(raw, mapping)
    valid, issues = processar_dados(sales)
    # A multiplicação pode transbordar mesmo com entradas finitas.
    with np.errstate(over="ignore", invalid="ignore"):
        revenue = valid["quantidade"] * valid["preco_unitario"].astype(float)
        cost = valid["quantidade"] * valid["custo_unitario"].astype(float)
        overflow = ~np.isfinite(revenue) | ~np.isfinite(cost)
    if overflow.any():
        rejected = valid.loc[overflow].assign(motivo_investigacao="valor financeiro fora do limite")
        issues = pd.concat([issues, rejected])
        valid = valid.loc[~overflow]
    return Base(valid.loc[:, list(COLUNAS_OBRIGATORIAS)], issues, len(raw), costs, units)


@lru_cache(maxsize=2)
def sample(name):
    filename = {"demo": "vendas.csv", "test": "vendas_teste.csv"}[name]
    return prepare(carregar_dados(ROOT / "data" / "raw" / filename))


def get_base(token, include_issues=False):
    if token in ("demo", "test"):
        return sample(token)
    info = consultar_metadados_base(token)
    if info is None:
        raise HTTPException(404, "Base de vendas não encontrada.")
    received, costs, units = info
    sales = consultar_base(token).loc[:, list(COLUNAS_OBRIGATORIAS)]
    sales["data"] = pd.to_datetime(sales["data"], format="%Y-%m-%d")
    issues = consultar_pendencias_base(token) if include_issues else pd.DataFrame()
    return Base(sales, issues, received, bool(costs), bool(units))


def describe(base):
    dates = base.sales["data"].dt.date
    return {
        "filters": {key: sorted(base.sales[key].unique()) for key in DIMENSIONS},
        "start": str(dates.min()) if len(dates) else "",
        "end": str(dates.max()) if len(dates) else "",
        "sourceRows": base.source_rows,
        "validRows": len(base.sales),
        "issues": len(base.issues),
        "costs": base.costs,
        "units": base.units,
    }


def filtered(base, query):
    sales = base.sales
    dates = sales["data"].dt.strftime("%Y-%m-%d")
    mask = pd.Series(True, index=sales.index)
    start, end = date_bounds(query)
    for value, compare in ((start, dates.ge), (end, dates.le)):
        if value:
            mask &= compare(value.isoformat())
    for key in DIMENSIONS:
        if query.get(key):
            mask &= sales[key].eq(query[key])
    return sales.loc[mask]


def records(frame):
    return json.loads(frame.to_json(orient="records", date_format="iso", date_unit="s"))


def display_columns(frame, base):
    hidden = []
    if not base.costs:
        hidden.extend(("custo_unitario", "custo_total", "lucro_bruto", "margem_lucro_pct"))
    if not base.units:
        hidden.extend(("quantidade", "preco_unitario", "custo_unitario", "unidades_vendidas"))
    return frame.drop(columns=hidden, errors="ignore")


def analyze(base, query):
    period = previous_period(query)
    sales = filtered(base, query)
    analysis = analisar_vendas(sales) if not sales.empty else None
    page = min(max(1, int(query.get("page", "1"))), max(1, (len(sales) + PAGE_SIZE - 1) // PAGE_SIZE))
    offset = (page - 1) * PAGE_SIZE
    result = {"page": page, "count": len(sales), "sales": [], "metrics": {}, "groups": {}}
    if analysis:
        result["sales"] = records(display_columns(analysis["vendas"].iloc[offset:offset + PAGE_SIZE], base))
        for name in ("mensal", "categorias", "produtos", "vendedores"):
            frame = analysis[name]
            if (name == "categorias" and not base.costs) or (name == "produtos" and not base.units):
                frame = frame.sort_values("faturamento", ascending=False, kind="stable")
            result["groups"][name] = records(display_columns(frame if name == "mensal" else frame.head(10), base))
        result["metrics"] = records(display_columns(pd.DataFrame([analysis["indicadores"]]), base))[0]
    if period:
        previous = filtered(base, {**query, "start": period[0].isoformat(), "end": period[1].isoformat()})
        previous_units = int(previous["quantidade"].sum()) if base.units else None
        previous_revenue = float((previous["quantidade"] * previous["preco_unitario"].astype(float)).sum())
        if not np.isfinite(previous_revenue):
            raise ValueError("O faturamento do período anterior excede o limite numérico.")
        result["comparison"] = comparison(period,
            {"revenue": result["metrics"].get("faturamento_total", 0), "sales": len(sales),
             "units": int(sales["quantidade"].sum()) if base.units else None},
            {"revenue": previous_revenue,
             "sales": len(previous), "units": previous_units})
    return result


async def upload(request):
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "Envie um arquivo CSV ou XLSX.")
    if int(request.headers.get("content-length", "0")) > LIMITE_UPLOAD_BYTES:
        raise HTTPException(413, "O arquivo excede o limite de 50 MB.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > LIMITE_UPLOAD_BYTES:
            raise HTTPException(413, "O arquivo excede o limite de 50 MB.")
        data.extend(chunk)
    name = request.query_params.get("name", "")
    return await run_in_threadpool(import_file, name, data, request.query_params)


def import_file(name, content, query):
    raw = carregar_upload_bruto(name, content)
    mapping = sugerir_mapeamento(raw.columns)
    if query.get("preview") == "1":
        return JSONResponse({"columns": list(raw.columns), "fields": CAMPOS_EXIBICAO, "mapping": mapping})
    if query.get("mapping"):
        provided = json.loads(query["mapping"])
        if not isinstance(provided, dict) or any(
            key not in CAMPOS_EXIBICAO or not isinstance(value, str)
            or (value != IGNORAR_COLUNA and value not in raw.columns)
            for key, value in provided.items()
        ):
            raise ValueError("Confira as colunas associadas ao arquivo.")
        mapping = provided
    canonical = all(mapping.get(key) == key for key in COLUNAS_OBRIGATORIAS)
    base = prepare(raw, None if canonical else mapping)
    token = salvar_base(
        base.sales, name, registros_recebidos=base.source_rows, custo_disponivel=base.costs,
        quantidade_disponivel=base.units, pendencias=base.issues, arquivo_original=content,
        duplicatas_removidas=base.source_rows - len(base.sales) - len(base.issues),
    )
    return JSONResponse({"token": token, **describe(base)})


def bases(request):
    return JSONResponse(records(consultar_bases().loc[:, ["dataset_id", "nome"]]))


def data(request):
    base = get_base(request.path_params["token"], include_issues=True)
    return JSONResponse(describe(base))


def dashboard(request):
    return JSONResponse(analyze(get_base(request.path_params["token"]), request.query_params))


def export(request):
    kind = request.path_params["kind"]
    base = get_base(request.path_params["token"], include_issues=kind == "pendencias")
    if kind == "pendencias":
        frame = base.issues
    else:
        frame = filtered(base, request.query_params)
    if kind == "xlsx" and not frame.empty:
        content = gerar_excel_em_memoria(frame, base.costs, base.units)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = "vendas.xlsx"
    elif kind in ("csv", "pendencias"):
        content = proteger_dados_para_planilha(display_columns(frame, base)).to_csv(index=False).encode("utf-8-sig")
        media_type = "text/csv"
        filename = "pendencias.csv" if kind == "pendencias" else "vendas.csv"
    else:
        raise HTTPException(404, "Relatório indisponível para este recorte.")
    return Response(content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def asset(request):
    name = request.path_params.get("name", "index.html")
    path = {"index.html": WEB / "index.html", "style.css": WEB / "style.css",
            "app.js": WEB / "dist" / "app.js", "admin.js": WEB / "dist" / "admin.js"}.get(name)
    if path is None or not path.is_file():
        raise HTTPException(404, "Arquivo indisponível. Compile o frontend com npm run build.")
    return FileResponse(path)


async def error_response(request, error):
    status = error.status_code if isinstance(error, HTTPException) else 400
    detail = getattr(error, "detail", str(error))
    return JSONResponse({"error": detail or "Não foi possível ler a solicitação."}, status_code=status)


async def response_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "default-src 'self'; object-src 'none'; frame-ancestors 'none'"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


app = Starlette(routes=[
    Route("/", asset),
    Route("/api/import", upload, methods=["POST"]),
    Route("/api/bases", bases),
    *growth_routes,
    Route("/api/bases/{token}", data),
    Route("/api/bases/{token}/analise", dashboard),
    Route("/api/bases/{token}/export/{kind}", export),
    Route("/dist/{name}", asset),
    Route("/{name}", asset),
], middleware=[
    Middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]"]),
    Middleware(BaseHTTPMiddleware, dispatch=response_headers),
], exception_handlers={HTTPException: error_response, ValueError: error_response, ClientDisconnect: error_response})
