# -*- coding: utf-8 -*-
"""
Consulta do CNPJ na Receita (consulta pública: BrasilAPI, reserva cnpj.ws) guardada no banco.

Pedido da Karine (08/12/2026): quem mandou o cartão CNPJ emitido em outro dia não precisa
reenviar — a consulta feita depois da inscrição, mostrando ATIVA e associação, vale como
o cartão do dia (leitura/regras_ia.py, _cartao). Só o número do CNPJ sai do sistema.

Banco: "receita/<cnpj>" -> {"quando": "dd/mm/aaaa", "situacao", "natureza_codigo", "natureza",
"data_abertura", "razao_social"}.
"""
import datetime as dt
import json
import time

from regras import nuvem

PREFIXO = "receita/"
_cache = {"em": 0.0, "dados": None}


def carregar_todas():
    """{cnpj: consulta} (guardado 60 s na memória)."""
    if _cache["dados"] is not None and time.time() - _cache["em"] < 60:
        return _cache["dados"]
    dados = {}
    try:
        if nuvem.ativo():
            for chave, txt in nuvem.ler_prefixo(PREFIXO).items():
                try:
                    dados[chave[len(PREFIXO):]] = json.loads(txt)
                except Exception:
                    continue
    except Exception:
        dados = _cache["dados"] or {}
    _cache.update(em=time.time(), dados=dados)
    return dados


def consultar(cnpjs, quem=""):
    """Consulta na Receita e grava. Devolve {cnpj: consulta ou None (não respondeu)}."""
    from leitura import cnpj_online
    hoje = dt.date.today().strftime("%d/%m/%Y")
    saida, gravar = {}, {}
    for c in cnpjs:
        r = cnpj_online.consultar(c)
        if not r:
            saida[c] = None
            continue
        d = {"quando": hoje, "situacao": r.get("situacao"), "natureza_codigo": r.get("natureza_codigo"),
             "natureza": r.get("natureza"), "data_abertura": r.get("data_abertura"),
             "razao_social": r.get("razao_social")}
        saida[c] = d
        gravar[PREFIXO + c] = json.dumps(d, ensure_ascii=False)
    if gravar and nuvem.ativo():
        nuvem.gravar(gravar)
        nuvem.registrar("consulta_receita", {"consultados": len(gravar), "sem_resposta": len(cnpjs) - len(gravar)})
        _cache["dados"] = None
    return saida
