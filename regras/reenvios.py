# -*- coding: utf-8 -*-
"""
Organizações que se inscreveram MAIS DE UMA VEZ (mesmo CNPJ). A base guarda só a
inscrição mais recente de cada CNPJ ("vale a última"); aqui fica o histórico dos
envios, para a tela mostrar "2 envios · vale o de 05/12" e explicar por que o Wix
tem mais envios do que o sistema tem organizações.

Gravado a cada atualização do Wix no banco: "base/reenvios" ->
{cnpj (dígitos): [datas de envio em ordem]} — só os CNPJs com 2+ envios.
"""
import json
import time

from regras.memoria import so_digitos

CHAVE = "base/reenvios"
_cache = {"em": 0.0, "dados": None}


def calcular(novos):
    """`novos`: TODOS os envios do Wix já normalizados (com cnpj e data_envio)."""
    envios = {}
    for _, r in novos.iterrows():
        d = so_digitos(r.get("cnpj", ""))
        if d:
            envios.setdefault(d, []).append(str(r.get("data_envio") or "")[:19])
    return {d: sorted(datas) for d, datas in envios.items() if len(datas) > 1}


def salvar(reenvios):
    from regras import nuvem
    if nuvem.ativo():
        nuvem.gravar({CHAVE: json.dumps(reenvios, ensure_ascii=False)})
    _cache.update(em=time.time(), dados=reenvios)


def carregar():
    if _cache["dados"] is not None and time.time() - _cache["em"] < 60:
        return _cache["dados"]
    dados = {}
    try:
        from regras import nuvem
        if nuvem.ativo():
            txt = nuvem.ler(CHAVE)
            dados = json.loads(txt) if txt else {}
    except Exception:
        dados = _cache["dados"] or {}
    _cache.update(em=time.time(), dados=dados)
    return dados


def data_br(iso):
    s = str(iso or "")
    return f"{s[8:10]}/{s[5:7]}" if len(s) >= 10 else s


def rotulo(cnpj, reenvios=None):
    """'2 envios' (ou "") para a coluna do Ranking."""
    datas = (reenvios if reenvios is not None else carregar()).get(so_digitos(cnpj))
    return f"{len(datas)} envios" if datas else ""
