from datetime import date
from io import BytesIO
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest


def test_dashboard_renderiza_metricas_e_graficos():
    caminho_app = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
    app = AppTest.from_file(str(caminho_app)).run(timeout=30)

    assert len(app.exception) == 0
    assert len(app.metric) == 10
    assert len(app.get("plotly_chart")) == 6


def test_dashboard_navega_para_central_de_ajuda():
    caminho_app = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
    app = AppTest.from_file(str(caminho_app)).run(timeout=30)
    app.switch_page("pages/ajuda.py").run(timeout=30)

    assert len(app.exception) == 0
    assert [titulo.value for titulo in app.title] == ["Central de Ajuda"]
    assert any("Como começar" in subtitulo.value for subtitulo in app.subheader)


def test_dashboard_paginas_analiticas_renderizam():
    caminho_app = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
    paginas = [
        "pages/vendas.py",
        "pages/produtos.py",
        "pages/comercial.py",
        "pages/temporal.py",
        "pages/dados.py",
        "pages/relatorios.py",
    ]
    for pagina in paginas:
        app = AppTest.from_file(str(caminho_app)).run(timeout=30)
        app.switch_page(pagina).run(timeout=30)
        assert len(app.exception) == 0, pagina


def test_dashboard_recebe_csv(vendas_validas):
    caminho_app = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
    app = AppTest.from_file(str(caminho_app)).run(timeout=30)
    conteudo = vendas_validas.to_csv(index=False).encode("utf-8-sig")
    app.file_uploader[0].upload("upload.csv", conteudo, "text/csv").run(timeout=30)

    assert len(app.exception) == 0
    assert len(app.metric) == 10


def test_dashboard_recebe_csv_cp1252(vendas_validas):
    caminho_app = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
    app = AppTest.from_file(str(caminho_app)).run(timeout=30)
    vendas_validas.loc[:, "categoria"] = "Informática"
    conteudo = vendas_validas.to_csv(index=False).encode("cp1252")

    app.file_uploader[0].upload("vendas_windows.csv", conteudo, "text/csv").run(
        timeout=30
    )

    assert len(app.exception) == 0
    assert len(app.metric) == 10


def test_dashboard_recebe_csv_brasileiro(vendas_validas):
    caminho_app = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
    app = AppTest.from_file(str(caminho_app)).run(timeout=30)
    vendas_validas.loc[0, "preco_unitario"] = 1234.5
    conteudo = vendas_validas.to_csv(
        index=False, sep=";", decimal=","
    ).encode("utf-8-sig")

    app.file_uploader[0].upload("vendas_brasileiras.csv", conteudo, "text/csv").run(
        timeout=30
    )

    assert len(app.exception) == 0
    assert app.metric[0].value == "R$ 2.529,00"


def test_dashboard_recebe_xlsx(vendas_validas):
    caminho_app = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
    app = AppTest.from_file(str(caminho_app)).run(timeout=30)
    arquivo = BytesIO()
    vendas_validas.to_excel(arquivo, index=False)
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    app.file_uploader[0].upload("upload.xlsx", arquivo.getvalue(), mime).run(timeout=30)

    assert len(app.exception) == 0
    assert len(app.metric) == 10


def test_dashboard_exibe_margem_indefinida_com_faturamento_zero(vendas_validas):
    caminho_app = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
    app = AppTest.from_file(str(caminho_app)).run(timeout=30)
    venda = vendas_validas.iloc[:1].copy()
    venda.loc[:, "preco_unitario"] = 0
    venda.loc[:, "custo_unitario"] = 0
    conteudo = venda.to_csv(index=False).encode("utf-8-sig")

    app.file_uploader[0].upload("venda_sem_faturamento.csv", conteudo, "text/csv").run(
        timeout=30
    )

    assert len(app.exception) == 0
    margem = next(metrica for metrica in app.metric if metrica.label == "Margem")
    assert margem.value == "—"


def test_dashboard_aplica_filtros_de_periodo_e_dimensoes(vendas_validas):
    caminho_app = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
    app = AppTest.from_file(str(caminho_app)).run(timeout=30)
    conteudo = vendas_validas.to_csv(index=False).encode("utf-8-sig")
    app.file_uploader[0].upload("filtros.csv", conteudo, "text/csv").run(timeout=30)

    app.date_input[0].set_value((date(2026, 1, 10), date(2026, 1, 10)))
    app.multiselect[0].set_value(["Notebook"])
    app.multiselect[1].set_value(["Eletrônicos"])
    app.multiselect[2].set_value(["Ana"])
    app.run(timeout=30)

    assert len(app.exception) == 0
    assert len(app.metric) == 10
    assert app.metric[0].value == "R$ 200,00"
    assert app.metric[5].value == "1"
    assert app.metric[6].value == "2"


def test_dashboard_informa_quando_filtros_nao_encontram_vendas(vendas_validas):
    caminho_app = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
    app = AppTest.from_file(str(caminho_app)).run(timeout=30)
    conteudo = vendas_validas.to_csv(index=False).encode("utf-8-sig")
    app.file_uploader[0].upload("filtros.csv", conteudo, "text/csv").run(timeout=30)

    app.multiselect[0].set_value([]).run(timeout=30)

    assert len(app.exception) == 0
    assert app.info[0].value == "Nenhuma venda corresponde aos filtros selecionados."
    assert len(app.metric) == 0


def test_dashboard_exibe_erro_para_esquema_invalido():
    caminho_app = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
    app = AppTest.from_file(str(caminho_app)).run(timeout=30)
    conteudo = b"coluna_desconhecida\nvalor\n"

    app.file_uploader[0].upload("invalido.csv", conteudo, "text/csv").run(timeout=30)

    assert len(app.exception) == 0
    assert len(app.error) == 1
    assert "Colunas obrigatórias ausentes" in app.error[0].value


def test_dashboard_exibe_erro_para_planilha_com_esquema_invalido():
    caminho_app = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
    app = AppTest.from_file(str(caminho_app)).run(timeout=30)
    arquivo = BytesIO()
    pd.DataFrame({"coluna_desconhecida": ["valor"]}).to_excel(
        arquivo, index=False
    )
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    app.file_uploader[0].upload("invalido.xlsx", arquivo.getvalue(), mime).run(
        timeout=30
    )

    assert len(app.exception) == 0
    assert len(app.error) == 1
    assert "Colunas obrigatórias ausentes" in app.error[0].value
