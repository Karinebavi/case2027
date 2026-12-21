# -*- coding: utf-8 -*-
"""Documentos dentro do Ranking (08/12/2026): só a APTA ganha posição; cartão de outra data
confirmado na Receita depois da inscrição vale como o cartão do dia."""
import pandas as pd

from leitura import regras_ia as R
from regras import classificacao, doc_status
from testes.test_regras_ia import INSCRICAO, _leitura


def _rf(**k):
    base = {"quando": "08/12/2026", "situacao": "ATIVA", "natureza_codigo": "3999",
            "natureza": "Associação Privada"}
    base.update(k)
    return base


def _emissao(rf):
    av = R.avaliar(_leitura(cartao__data_emissao="01/10/2026"), data_inscricao=INSCRICAO, receita=rf)
    return [i["status"] for i in av["itens"] if i["item"] == "Data de emissão"], av["resultado"]


def test_cartao_de_outra_data_confirmado_na_receita_vale():
    assert _emissao(_rf()) == (["OK"], "APTO")


def test_receita_nao_resolve_se_inativa_empresa_ou_consulta_antiga():
    assert _emissao(_rf(situacao="BAIXADA"))[0] == ["ATENCAO"]
    assert _emissao(_rf(natureza_codigo="2062"))[0] == ["ATENCAO"]
    assert _emissao(_rf(quando="01/11/2026"))[0] == ["ATENCAO"]  # antes da inscrição
    assert _emissao(None)[0] == ["ATENCAO"]


def _scored():
    return pd.DataFrame({
        "CNPJ": ["11.111.111/0001-11", "22.222.222/0001-22", "33.333.333/0001-33", "44.444.444/0001-44"],
        "Nota": [60, 55, 50, 40],
        "Status": ["Em classificação"] * 3 + ["Eliminada"],
        "_data_fundacao": ["01/01/2000"] * 4,
    })


def test_so_apta_ganha_posicao():
    docs = {"11111111000111": {"resultado": "APTO_COM_AJUSTES", "motivo": "cartão"},
            "22222222000122": {"resultado": "APTO"},
            "44444444000144": {"resultado": "APTO"}}
    df = classificacao.classificar(_scored(), vagas=10, docs=docs)
    sit = dict(zip(df["CNPJ"], df["Situação"]))
    pos = dict(zip(df["CNPJ"], df["Posição"]))
    assert sit["11.111.111/0001-11"] == "Pendente (documentos)" and pos["11.111.111/0001-11"] is None
    assert sit["22.222.222/0001-22"] == "Classificada" and pos["22.222.222/0001-22"] == 1
    assert sit["33.333.333/0001-33"] == "Aguardando leitura"
    assert sit["44.444.444/0001-44"] == "Eliminada"


def test_sem_docs_classifica_como_antes():
    df = classificacao.classificar(_scored(), vagas=10)
    assert list(df["Posição"][:3]) == [1, 2, 3]


def test_doc_status_decisao_manual_e_leitura():
    dados = pd.DataFrame({"cnpj": ["11111111000111", "22222222000122", "33333333000133"],
                          "data_envio": ["06/11/2026"] * 3, "cidade": ["Cidade Exemplo"] * 3, "uf": ["MG"] * 3})
    estado = {"11111111000111": {"doc_status": "aprovada"},
              "22222222000122": {"doc_leitura": {"leitura": _leitura(cartao__data_emissao="01/10/2026")}}}
    r = doc_status.resultados(estado, dados, receita={}, avisos_docs={
        "22222222000122": {"avisada_em": "08/12/2026 10:00", "espera": "nova_inscricao"}})
    assert r["11111111000111"]["resultado"] == "APTO"
    assert r["22222222000122"]["resultado"] == "APTO_COM_AJUSTES"
    assert r["22222222000122"]["cartao_data"] is True
    assert "aguardando nova inscrição" in r["22222222000122"]["aviso"]
    assert r["33333333000133"]["resultado"] == "NAO_LIDA"
    # com a Receita confirmando depois da inscrição, a mesma leitura fica APTA
    r2 = doc_status.resultados(estado, dados, receita={"22222222000122": _rf()})
    assert r2["22222222000122"]["resultado"] == "APTO"


# Karine (10/12/2026): estatuto sem esporte em lugar nenhum = eliminada, sem aviso;
# esporte só fora do artigo de finalidades continua pendente (Não apta).
def test_estatuto_sem_esporte_nenhum_elimina_sem_aviso():
    dados = pd.DataFrame({"cnpj": ["11111111000111", "22222222000122", "33333333000133"],
                          "data_envio": ["06/11/2026"] * 3, "cidade": ["Cidade Exemplo"] * 3, "uf": ["MG"] * 3})
    estado = {"11111111000111": {"doc_leitura": {"leitura": _leitura(estatuto__finalidade__local="nao_encontrado")}},
              "22222222000122": {"doc_leitura": {"leitura": _leitura(estatuto__finalidade__local="prerrogativas")}},
              "33333333000133": {"doc_status": "aprovada",
                                 "doc_leitura": {"leitura": _leitura(estatuto__finalidade__local="nao_encontrado")}}}
    r = doc_status.resultados(estado, dados, receita={})
    assert r["11111111000111"]["resultado"] == "ELIMINADA" and r["11111111000111"]["pontos"] == []
    assert r["22222222000122"]["resultado"] == "NAO_APTO" and r["22222222000122"]["pontos"]
    assert r["33333333000133"]["resultado"] == "APTO"  # a equipe aprovou: vale a decisão dela


def test_eliminada_pelo_estatuto_sai_do_ranking_com_motivo():
    scored = _scored()
    scored["Motivo"] = ""
    docs = {"11111111000111": {"resultado": "ELIMINADA"}, "22222222000122": {"resultado": "APTO"}}
    df = classificacao.classificar(scored, vagas=10, docs=docs)
    r = df.set_index("CNPJ")
    assert r.loc["11.111.111/0001-11", "Status"] == "Eliminada"
    assert r.loc["11.111.111/0001-11", "Situação"] == "Eliminada"
    assert r.loc["11.111.111/0001-11", "Posição"] is None
    assert "sem esporte" in r.loc["11.111.111/0001-11", "Motivo"]
    assert r.loc["22.222.222/0001-22", "Posição"] == 1


# Karine (15/12/2026): o "A resolver" mostra o que a equipe deve conferir no documento,
# sem mandar nada à organização.
def test_so_conferencia_da_equipe_traz_o_que_conferir():
    dados = pd.DataFrame({"cnpj": ["11111111000111"], "data_envio": ["06/11/2026"],
                          "cidade": ["Cidade Exemplo"], "uf": ["MG"]})
    estado = {"11111111000111": {"doc_leitura": {"leitura": _leitura(cartao__situacao_cadastral="")}}}
    r = doc_status.resultados(estado, dados, receita={})["11111111000111"]
    assert r["resultado"] == "APTO_COM_AJUSTES"
    assert r["motivo"].startswith("Conferência da equipe")
    assert r["pontos"] == []
    assert r["confira"] == ["Situação cadastral: Não deu para ler a situação cadastral."]


def test_receita_resolve_data_ilegivel_sem_conferencia():
    dig = "22222222000122"
    dados = pd.DataFrame({"cnpj": [dig], "data_envio": ["06/11/2026"],
                          "cidade": ["Cidade Exemplo"], "uf": ["MG"]})
    estado = {dig: {"doc_leitura": {"leitura": _leitura(cartao__data_emissao=None)}}}
    for rf in (None, _rf(quando="01/11/2026"), _rf(situacao="BAIXADA"),
               _rf(natureza_codigo="2062"), _rf(natureza_codigo=None)):
        r = doc_status.resultados(estado, dados, receita={dig: rf})[dig]
        assert r["cartao_data"] and r["confira"]
    r = doc_status.resultados(estado, dados, receita={dig: _rf()})[dig]
    assert r["resultado"] == "APTO" and not r["cartao_data"] and not r["confira"]
    assert "08/12/2026" in r["cartao_receita"]
    estado[dig]["doc_leitura"]["leitura"]["cartao"]["data_abertura"] = None
    r = doc_status.resultados(estado, dados, receita={dig: _rf()})[dig]
    assert r["resultado"] == "APTO_COM_AJUSTES" and not r["cartao_data"]
    assert len(r["confira"]) == 1 and "Data de abertura" in r["confira"][0]

def test_revisao_exige_versao_e_artigo_de_finalidades():
    dig = "22222222000122"
    dados = pd.DataFrame({"cnpj": [dig], "id_envio": ["abc"], "data_fundacao": ["2077-07-13"],
                          "estatuto": ["Não"], "disponibilidade": ["Não"]})
    fin = {"local": "prerrogativas", "artigo": "Art. 2", "trecho": "Promoção do esporte"}
    rev = {"versao": "abc|1", "abertura": "2009-11-12", "data_original": "2077-07-13",
           "data_leitura": "01/12/2026",
           "leitura_revisada": {"leitura": {"estatuto": {"finalidade": fin}}}}
    estado = {dig: {"doc_auto": {"versao": "abc|1"}, "doc_leitura": {"data": "01/12/2026"},
                    "doc_revisao": rev}}
    assert doc_status.dados_conferidos(dados, estado).iloc[0].estatuto == "Não"
    fin["local"] = "artigo_de_finalidades"
    r = doc_status.dados_conferidos(dados, estado).iloc[0]
    assert r.estatuto == "Sim" and r.data_fundacao == "2009-11-12" and r.disponibilidade == "Não"
    assert dados.iloc[0].estatuto == "Não" and dados.iloc[0].data_fundacao == "2077-07-13"
    estado[dig]["doc_auto"]["versao"] = "abc|2"
    assert doc_status.dados_conferidos(dados, estado).equals(dados)


# Karine (21/12/2026): sem o cartão CNPJ, a consulta na Receita depois da inscrição vale no lugar dele.
def test_cartao_nao_enviado_resolvido_pela_receita():
    sem = _leitura(cartao=None)
    av = R.avaliar(sem, data_inscricao=INSCRICAO)
    assert av["resultado"] == "NAO_APTO" and "cartão CNPJ" in av["faltam"]
    av2 = R.avaliar(sem, data_inscricao=INSCRICAO, receita=_rf())
    assert "cartão CNPJ" not in av2["faltam"]
    assert [i["status"] for i in av2["itens"] if i["item"] == "Cartão CNPJ"] == ["OK"]
    # empresa (natureza 2xxx) ou consulta anterior à inscrição não valem
    assert R.avaliar(sem, data_inscricao=INSCRICAO, receita=_rf(natureza_codigo="2062"))["resultado"] == "NAO_APTO"
    assert R.avaliar(sem, data_inscricao=INSCRICAO, receita=_rf(quando="01/01/2026"))["resultado"] == "NAO_APTO"
    # o Ranking passa a oferecer a consulta para quem não mandou o cartão
    dados = pd.DataFrame({"cnpj": ["11111111000111"], "data_envio": ["06/11/2026"],
                          "cidade": ["Cidade Exemplo"], "uf": ["MG"]})
    r = doc_status.resultados({"11111111000111": {"doc_leitura": {"leitura": sem}}}, dados, receita={})
    assert r["11111111000111"]["cartao_data"] is True
