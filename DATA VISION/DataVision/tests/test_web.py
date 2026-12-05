import json
from functools import partial
from io import BytesIO
from types import SimpleNamespace

from openpyxl import load_workbook

from src import database, web


def test_base_mapeada_reaberta_preserva_recorte_e_disponibilidade(tmp_path, monkeypatch):
    path = tmp_path / "web.sqlite3"
    for name in ("salvar_base", "consultar_metadados_base", "consultar_base", "consultar_pendencias_base"):
        monkeypatch.setattr(web, name, partial(getattr(database, name), caminho=path))

    content = b"Date,Item,Total\n2026-01-05,Mouse,100\n01/02/2026,Teclado,200\ninvalida,Mouse,500\n"
    preview = json.loads(web.import_file("vendas.csv", content, {"preview": "1"}).body)
    imported = json.loads(web.import_file("vendas.csv", content, {"mapping": json.dumps(preview["mapping"])}).body)
    token = imported["token"]
    base = web.get_base(token, include_issues=True)
    assert web.describe(base)["issues"] == 1
    assert database.consultar_arquivo_original(token, caminho=path) == content

    query = {"end": "2026-01-31"}
    result = web.analyze(base, query)
    assert result["count"] == 1
    assert result["metrics"]["faturamento_total"] == 100
    assert "custo_total" not in result["metrics"]
    assert "quantidade" not in result["sales"][0]

    request = SimpleNamespace(path_params={"token": token, "kind": "xlsx"}, query_params=query)
    workbook = load_workbook(BytesIO(web.export(request).body), read_only=True)
    try:
        assert len(list(workbook["Vendas"].values)) == 2
    finally:
        workbook.close()


def test_comparacao_na_base_demonstrativa():
    result = web.analyze(web.sample("demo"), {"start": "2026-02-01", "end": "2026-02-28", "compare": "previous"})
    assert result["comparison"]["start"] == "2026-01-04"
    assert result["comparison"]["end"] == "2026-01-31"
    assert result["comparison"]["metrics"]["revenue"]["growthPct"] is not None
