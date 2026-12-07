# -*- coding: utf-8 -*-
"""Quem se inscreveu mais de uma vez e quem refez a inscrição depois do aviso (dados INVENTADOS)."""
import pandas as pd

from regras import reenvios
from telas import resultado


def test_conta_os_envios_repetidos_e_qual_vale():
    novos = pd.DataFrame({"cnpj": ["11.222.333/0001-81", "11222333000181", "99.888.777/0001-61", ""],
                          "data_envio": ["2026-12-01T10:00:00", "2026-12-05T09:00:00", "2026-12-02T08:00:00", ""]})
    rep = reenvios.calcular(novos)
    assert rep == {"11222333000181": ["2026-12-01T10:00:00", "2026-12-05T09:00:00"]}
    assert reenvios.rotulo("11.222.333/0001-81", rep) == "2 envios" and reenvios.rotulo("99888777000161", rep) == ""
    assert reenvios.data_br(rep["11222333000181"][-1]) == "05/12"


def test_avisada_que_refez_aparece_requalificada():
    LIE, AINDA = "Leis de Incentivo ao Esporte", "Ainda não tenho projeto na LIE"
    dados = pd.DataFrame({
        "id_envio": ["novo1", "novo2", "igual3"],
        "cnpj": ["11222333000181", "99888777000161", "55444333000122"],
        "nome_entidade": ["Associação A", "Associação B", "Associação C"],
        "data_envio": ["2026-12-05T09:00:00", "2026-12-06T09:00:00", "2026-11-20T09:00:00"],
        "p18": [LIE, LIE, LIE],
        "p20_lie": ["Tenho cadastro no Sistema da Lei de Incentivo (SLI), mas ainda sem projeto elaborado",
                    AINDA, AINDA]})
    feitos = {"velho1": {"cnpj": "11222333000181", "avisada_em": "27/11/2026 17:00"},   # refez e combina
              "velho2": {"cnpj": "99888777000161", "avisada_em": "27/11/2026 17:01"},   # refez, não combina
              "igual3": {"cnpj": "55444333000122", "avisada_em": "27/11/2026 17:02"}}   # ainda não refez
    f = pd.DataFrame({"dig": ["11222333000181", "99888777000161", "55444333000122"],
                      "Situação": ["Classificada", "Fila de espera", "Fila de espera"], "Nota": [50, 40, 38]})
    r = {x["nome"]: x for x in resultado._refizeram(dados, feitos, f)}
    assert set(r) == {"Associação A", "Associação B"}
    assert r["Associação A"]["combina"] and r["Associação A"]["situacao"] == "Classificada"
    assert not r["Associação B"]["combina"]
