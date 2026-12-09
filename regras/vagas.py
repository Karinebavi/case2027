# -*- coding: utf-8 -*-
"""
Quantidade de vagas (Karine, 09/12/2026): o número escolhido no Ranking fica salvo no banco
e vale para toda a equipe e para as próximas vezes que o sistema abrir — antes voltava
sozinho para 10 ao trocar de tela.

Banco: "config/vagas" -> {"vagas": 18, "quando": "dd/mm/aaaa hh:mm", "quem": "..."}.
"""
import datetime as dt
import json

from regras import nuvem

CHAVE = "config/vagas"
PADRAO = 10


def carregar():
    """Vagas salvas no banco (ou o padrão, 10)."""
    try:
        if nuvem.ativo():
            txt = nuvem.ler(CHAVE)
            if txt:
                n = int(json.loads(txt).get("vagas") or PADRAO)
                return n if n >= 1 else PADRAO
    except Exception as erro:  # sem banco: fica o padrão
        print(f"[vagas] {type(erro).__name__}")
    return PADRAO


def salvar(n, quem=""):
    n = int(n)
    if n < 1:
        raise ValueError("Vagas precisa ser 1 ou mais.")
    if nuvem.ativo():
        nuvem.gravar({CHAVE: json.dumps({"vagas": n, "quando": dt.datetime.now().strftime("%d/%m/%Y %H:%M"),
                                         "quem": quem}, ensure_ascii=False)})
    return n
