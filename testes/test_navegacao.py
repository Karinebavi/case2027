"""Percorre as áreas de trabalho com a base de exemplo e integrações desligadas."""
import pytest
from streamlit.testing.v1 import AppTest

_TELA = """
import pandas as pd
import streamlit as st
from regras import normalizacao, mapeamento, processo
from regras.memoria import so_digitos
from telas import {pagina}

if "dados" not in st.session_state:
    bruto = pd.read_csv("base/exemplo.csv", dtype=str).fillna("")
    dados = normalizacao.normalizar(bruto, mapeamento.auto_map(list(bruto.columns)))
    st.session_state["dados"] = dados
    st.session_state["mapa"] = normalizacao.mapa_identidade()
    st.session_state["mapa_ok"] = True
    est = dict()
    for i, cnpj in enumerate(dados["cnpj"]):
        reg = processo.registro(est, so_digitos(cnpj))
        reg["doc_status"] = "aprovada"
        if i % 2:
            reg["entrevista_status"] = "aprovada"
    st.session_state["processo"] = est
{pagina}.mostrar()
"""


@pytest.mark.parametrize("pagina,areas", [
    ("resultado", ["A resolver", "Sugestões", "Classificação"]),
    ("importar", ["Conferir CNPJ", "Listas", "Importação", "Histórico", "Organizações"]),
    ("dashboard", ["Território", "Evolução", "Perfil", "Qualidade", "Visão geral"]),
    ("analises", ["Planilha", "Organizações"]),
    ("entrevistas", ["Realizar entrevista", "Agenda"]),
    ("fichas", ["Comunicação", "Reservas", "Dentro das vagas"]),
    ("documental", ["Leitura manual", "Relatórios", "Descartadas", "Organizações"]),
])
def test_secoes(pagina, areas, monkeypatch):
    from regras import nuvem, wix, acompanhamento
    monkeypatch.setenv("CASE_TESTE", "1")
    for modulo in (nuvem, wix, acompanhamento):
        monkeypatch.setattr(modulo, "ativo", lambda: False)
    at = AppTest.from_string(_TELA.format(pagina=pagina), default_timeout=120).run()
    assert not at.exception, [e.value for e in at.exception]
    if pagina == "resultado":
        at.text_input(key="rk_busca").set_value("Busca inexistente").run()
        assert at.info
        at.button(key="limpar_ranking").click().run()
        assert at.dataframe
        at.toggle(key="ranking_respostas").set_value(True).run()
        assert not at.exception
    for area in areas:
        at.segmented_control[0].set_value(area).run()
        assert not at.exception, [e.value for e in at.exception]
        if area == "Realizar entrevista" and at.selectbox:
            at.selectbox(key="entrevistada").select_index(0).run()
            assert any(b.label == "Salvar parecer" for b in at.button)
            assert not at.exception, [e.value for e in at.exception]
