# -*- coding: utf-8 -*-
"""Rotina diária dentro do sistema — banco falso em memória, nomes INVENTADOS."""
import datetime as dt

from streamlit.testing.v1 import AppTest

from regras import rotina

DIA = dt.date(2026, 12, 28)


class _Banco:
    def __init__(self):
        self.d = {}

    def gravar(self, itens):
        self.d.update(itens)

    def ler(self, chave):
        return self.d.get(chave)

    def ler_prefixo(self, prefixo):
        return {k: v for k, v in self.d.items() if k.startswith(prefixo)}


def _banco(monkeypatch):
    b = _Banco()
    for nome in ("gravar", "ler", "ler_prefixo"):
        monkeypatch.setattr(rotina.nuvem, nome, getattr(b, nome))
    return b


def test_hoje_e_no_horario_de_brasilia():
    assert rotina.hoje() == dt.datetime.now(rotina.BR).date()


def test_fila_vai_e_volta_do_banco(monkeypatch):
    _banco(monkeypatch)
    itens = [{"cnpj": "11222333000181", "nome": "Associação Exemplo", "motivo": "nunca lida"}]
    rotina.gravar_fila(itens, sem_documentos=2, leitura_liberada=False, data=DIA)
    f = rotina.ler_fila()
    assert f["data"] == "2026-12-28" and f["itens"] == itens
    assert f["sem_documentos"] == 2 and f["leitura_liberada"] is False


def test_sem_fila_devolve_none(monkeypatch):
    _banco(monkeypatch)
    assert rotina.ler_fila() is None


def test_resumos_do_mais_recente_para_o_mais_antigo(monkeypatch):
    _banco(monkeypatch)
    rotina.gravar_resumo("antigo", data=dt.date(2026, 12, 26))
    rotina.gravar_resumo("novo", data=DIA)
    assert list(rotina.resumos().items()) == [("2026-12-28", "novo"), ("2026-12-26", "antigo")]


def test_resumo_traz_contagens_e_nomes_sem_cnpj():
    texto = rotina.montar_resumo(
        DIA, 40, 5, {"APTO": 10, "APTO_COM_AJUSTES": 3, "NAO_APTO": 2, "NAO_LIDA": 20}, 1, "sem dados",
        novas=[("Clube Alfa", "Eliminada", "fora da área"), ("Clube Beta", "Classificada", "")],
        lidas=[("Clube Gama", "APTO", "")], fila=[("Clube Delta", "nunca lida")])
    assert "28/12/2026" in texto and "**40**" in texto and "10 aptas" in texto
    assert "Clube Alfa · Eliminada (fora da área)" in texto and "Clube Beta · Classificada" in texto
    assert "Clube Gama: APTO" in texto and "Ficaram para amanhã: 1" in texto
    assert "11222333" not in texto


def test_resumo_vazio_e_leitura_bloqueada():
    texto = rotina.montar_resumo(DIA, 0, 0, {}, 0, "-", [], [], [], leitura_liberada=False)
    assert texto.count("- nenhuma") == 2 and "bloqueada" in texto and "Ficaram" not in texto


def test_data_br():
    assert rotina.data_br("2026-12-28") == "28/12/2026"
    assert rotina.data_br("lixo") == "lixo"


_TELA = """
import json
import streamlit as st
from regras import nuvem, liberacao, monitor
banco = {
    "rotina/fila": json.dumps({"data": "2026-12-28", "quando": "2026-12-28T21:05:00+00:00",
                               "itens": [{"cnpj": "1", "nome": "Clube Delta", "motivo": "nunca lida"}],
                               "sem_documentos": 3, "leitura_liberada": True}),
    "rotina/resumo/2026-12-28": "#### Resumo do dia 28/12/2026",
    "rotina/resumo/2026-12-27": "#### Resumo do dia 27/12/2026",
}
nuvem.ativo = lambda: True
nuvem.ler = banco.get
nuvem.ler_prefixo = lambda p: {k: v for k, v in banco.items() if k.startswith(p)}
liberacao.estado = lambda: {"liberada": True}
monitor.consultar = lambda: ("success", "Resumo diário registrado")
from telas import rotina
rotina.mostrar()
"""


def test_tela_mostra_fila_e_resumos():
    at = AppTest.from_string(_TELA, default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.dataframe and "Clube Delta" in at.dataframe[0].value.to_string()
    assert at.selectbox[0].value == "2026-12-28"
    at.selectbox[0].set_value("2026-12-27").run()
    assert any("27/12/2026" in m.value for m in at.markdown)
