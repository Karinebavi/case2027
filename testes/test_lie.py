# -*- coding: utf-8 -*-
"""Conferência com a LIE federal pelo CNPJ e decisão da equipe na pergunta 22 (dados INVENTADOS)."""
import pandas as pd

from regras import base_dados, lie, mapeamento, pontuacao
from regras import cnpj as cnpj_mod

EXEC = cnpj_mod.completar("112223330001")     # diz que executou; a LIE só tem projeto aprovado
SEM = cnpj_mod.completar("223334440001")      # diz que não tem projeto; a LIE mostra um captado
OK = cnpj_mod.completar("334445550001")       # diz que executou e captou
DADOS = {"fontes": {"aptos_ate": "02/10/2026", "doacoes_ate": "30/03/2026"},
         "p": {EXEC: [1, 500000.0, 0.0, 0, "04/09/2026", "2600001"],
               SEM: [1, 300000.0, 1000.0, 0, "01/01/2023", "2300002"],
               OK: [2, 900000.0, 450000.0, 1, "01/02/2026", "2500003, 2500004"]}}
EXECUTEI = "Já executei ou estou executando projeto(s) na LIE"


def _linha(cnpj, p19, p23):
    return {"cnpj": cnpj, "nome": "Associação Exemplo", "p19": p19, "p20_lie": p23}


def test_situacao_na_lie():
    assert lie.executou(lie.info(OK, DADOS)) and not lie.executou(lie.info(EXEC, DADOS))
    assert lie.info("00000000000191", DADOS)["aprovados"] == 0
    assert "sem captação" in lie.resumo_texto(lie.info(EXEC, DADOS))
    assert lie.resumo_texto(lie.info("00000000000191", DADOS)) == "sem projeto na LIE"


def test_conferir_separa_o_que_decidir_do_informativo():
    linhas = [_linha(EXEC, "Leis de Incentivo ao Esporte", EXECUTEI),
              _linha(SEM, "Nunca executamos projetos", "Ainda não tenho projeto na LIE"),
              _linha(OK, "Leis de Incentivo ao Esporte", EXECUTEI),
              _linha("00000000000191", "Emenda Parlamentar", "Ainda não tenho projeto na LIE")]
    nao_conf, diverge = lie.conferir(linhas, DADOS, decis={})
    assert [x["cnpj"] for x in nao_conf] == [EXEC] and nao_conf[0]["decisao"] is None
    assert [x["cnpj"] for x in diverge] == [SEM]
    nao_conf, _ = lie.conferir(linhas, DADOS, decis={EXEC: {"pontuar": False}})
    assert nao_conf[0]["decisao"] is False


def test_sem_dados_da_lie_nao_sinaliza_nada():
    assert lie.conferir([_linha(EXEC, "Leis de Incentivo ao Esporte", EXECUTEI)], {"p": {}}, decis={}) == ([], [])


def test_decisao_da_equipe_muda_a_pergunta_22(monkeypatch):
    dados = pd.read_csv("base/exemplo.csv", dtype=str).fillna("")
    mapa = mapeamento.auto_map(list(dados.columns))
    dados.loc[0, mapa["cnpj"]] = cnpj_mod.formatar(EXEC)
    dados.loc[0, mapa["p19"]] = "Leis de Incentivo ao Esporte, Emenda Parlamentar"  # 2 mecanismos = 3 pontos
    monkeypatch.setattr(lie, "decisoes", lambda: {})
    antes = pontuacao.calcular(dados, mapa).loc[0, "b2"]
    monkeypatch.setattr(lie, "decisoes", lambda: {EXEC: {"pontuar": False}})
    depois = pontuacao.calcular(dados, mapa).loc[0, "b2"]
    assert (antes, depois) == (pontuacao._nota_mecanismo(2), pontuacao._nota_mecanismo(1))
    monkeypatch.setattr(lie, "decisoes", lambda: {EXEC: {"pontuar": True}})
    assert pontuacao.calcular(dados, mapa).loc[0, "b2"] == antes


def test_inscricao_de_teste_some_das_telas():
    df = pd.DataFrame({"cnpj": ["00.000.000/0000-00", cnpj_mod.formatar(OK)], "nome_entidade": ["teste", "Real"]})
    assert list(base_dados.para_telas(df)["nome_entidade"]) == ["Real"]
    assert len(base_dados.para_telas(df.iloc[1:])) == 1
