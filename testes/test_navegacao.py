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
    ("resultado", ["Consulta CNPJ", "A resolver", "Sugestões", "Classificação"]),
    ("importar", ["Conferir CNPJ", "Listas", "Importação", "Histórico", "Organizações"]),
    ("dashboard", ["Território", "Evolução", "Perfil", "Qualidade", "Visão geral"]),
    ("analises", ["Planilha", "Organizações"]),
    ("entrevistas", ["Realizar entrevista", "Agenda"]),
    ("fichas", ["Comunicação", "Reservas", "Dentro das vagas"]),
    ("documental", ["Eliminadas", "Consulta CNPJ", "Leitura manual", "Relatórios", "Descartadas", "Organizações"]),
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


def test_fila_de_avisos_documentais():
    app = AppTest.from_string("""
from unittest.mock import patch
import pandas as pd
import streamlit as st
from telas import resultado
nomes = {"11": "Primeira", "22": "Segunda"}
docs = {d: {"pontos": ["Ata"]} for d in nomes}
feitos = st.session_state.setdefault("feitos", {"11": {"avisada_em": "18/12"}})
with patch("regras.avisos.carregar", return_value=feitos), patch("telas._aviso.caixa_email"):
    resultado._avisar_documentos(pd.DataFrame({"cnpj": list(nomes)}), docs, nomes, iter([1]))
""").run(timeout=15)
    assert not app.exception
    assert app.selectbox[0].options == ["Segunda"]
    app.session_state["feitos"]["22"] = {"avisada_em": "19/12"}
    app.run()
    assert app.success and not app.selectbox
    app.toggle[0].set_value(True).run()
    assert app.selectbox[0].options == ["Primeira", "Segunda"]
    assert app.checkbox and not app.exception


def test_whatsapp_do_prontuario():
    from urllib.parse import unquote

    app = AppTest.from_string("""
import pandas as pd
import streamlit as st
from telas.documental import _whatsapp_documental
st.session_state["dados"] = pd.DataFrame([{"cnpj": "11", "whatsapp": "(41) 99999-0000"}])
_whatsapp_documental("11", "Exemplo", {"pontos": ["Registro da ata"], "confira": ["Interno"]})
_whatsapp_documental("11", "Outra", {"confira": ["Interno"]})
""").run(timeout=30)
    assert not app.exception
    links = app.get("link_button")
    assert len(links) == 1
    url = unquote(links[0].proto.url)
    assert url.startswith("https://wa.me/5541999990000?")
    assert "Exemplo" in url and "Registro da ata" in url and "Interno" not in url
