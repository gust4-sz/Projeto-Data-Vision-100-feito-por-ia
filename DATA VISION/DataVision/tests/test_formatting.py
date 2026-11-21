from src.formatting import (
    formatar_inteiro_br,
    formatar_moeda_br,
    formatar_percentual_br,
)


def test_formata_moeda_no_padrao_brasileiro():
    assert formatar_moeda_br(1234567.8) == "R$ 1.234.567,80"


def test_formata_percentual_sem_multiplicar():
    assert formatar_percentual_br(23.987) == "23,99%"


def test_formata_inteiro_e_valor_ausente():
    assert formatar_inteiro_br(12345) == "12.345"
    assert formatar_moeda_br(None) == "—"
