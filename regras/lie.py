# -*- coding: utf-8 -*-
"""
Conferência com a Lei de Incentivo ao Esporte (LIE), pedida pela Karine em 09/12/2026.

Os dados públicos da LIE (projetos aprovados, captação e projetos em execução, por CNPJ do
proponente) chegam do Painel LIE pela rotina diária, no banco:
  "lie/proponentes" -> {"fontes": {aptos_ate, doacoes_ate, gerado_em},
                        "p": {cnpj: [aprovados, valor_autorizado, captado, em_execucao, ultima_aprovacao, "nºs"]}}
Cada inscrição é cruzada pelo CNPJ assim que aparece no sistema.

Quem marca a LIE como mecanismo EXECUTADO (pergunta 22, "Esporte") ou diz na 23 que já
executou, sem captação nem projeto em execução na LIE, fica sinalizada para a equipe decidir
se a LIE pontua na 22:
  "lie/decisoes" -> {cnpj: {"pontuar": bool, "quem", "quando"}}
Sem decisão, a nota fica como sempre foi (a resposta da organização vale).
"""
import json
import time

from regras.memoria import so_digitos

CHAVE_DADOS = "lie/proponentes"
CHAVE_DECISOES = "lie/decisoes"
_cache = {"dados": (0.0, None), "decisoes": (0.0, None)}


def _ler(chave, nome, padrao, validade=300):
    em, valor = _cache[nome]
    if valor is not None and time.time() - em < validade:
        return valor
    valor = padrao
    try:
        from regras import nuvem
        if nuvem.ativo():
            txt = nuvem.ler(chave)
            valor = json.loads(txt) if txt else padrao
    except Exception:
        valor = _cache[nome][1] if _cache[nome][1] is not None else padrao
    _cache[nome] = (time.time(), valor)
    return valor


def carregar():
    """{"fontes": {...}, "p": {cnpj: [...]}} (vazio sem banco)."""
    return _ler(CHAVE_DADOS, "dados", {"fontes": {}, "p": {}})


def decisoes():
    return _ler(CHAVE_DECISOES, "decisoes", {}, validade=30)


def publicar(resumo):
    """Grava o resumo da LIE no banco (usado pela rotina diária)."""
    from regras import nuvem
    nuvem.gravar({CHAVE_DADOS: json.dumps(resumo, ensure_ascii=False, separators=(",", ":"))})
    _cache["dados"] = (time.time(), resumo)


def decidir(cnpj, pontuar, quem=""):
    """pontuar=None apaga a decisão (volta a valer a resposta da organização)."""
    from regras import nuvem
    atual = dict(decisoes())
    d = so_digitos(cnpj)
    if pontuar is None:
        atual.pop(d, None)
    else:
        atual[d] = {"pontuar": bool(pontuar), "quem": quem, "quando": time.strftime("%d/%m/%Y %H:%M")}
    nuvem.gravar({CHAVE_DECISOES: json.dumps(atual, ensure_ascii=False)})
    _cache["decisoes"] = (time.time(), atual)
    return atual


def info(cnpj, dados=None):
    """Situação do CNPJ na LIE: dict com aprovados, autorizado, captado, em_execucao, ultima, numeros."""
    p = (dados or carregar()).get("p", {}).get(so_digitos(cnpj))
    if not p:
        return {"aprovados": 0, "autorizado": 0.0, "captado": 0.0, "em_execucao": 0, "ultima": "", "numeros": ""}
    return dict(zip(("aprovados", "autorizado", "captado", "em_execucao", "ultima", "numeros"), p))


def executou(i):
    """Há sinal público de execução: captou recursos ou tem projeto em execução."""
    return i["captado"] > 0 or i["em_execucao"] > 0


def tem_projeto(i):
    return i["aprovados"] > 0 or executou(i)


def marca_execucao(p19, p23):
    """A organização diz que executa/executou na LIE: 22 marca "Esporte" ou a 23 diz "já executei"."""
    t22, t23 = str(p19 or ""), str(p23 or "").lower()
    return "Esporte" in t22 or "executei" in t23 or "executando" in t23


def diz_sem_projeto(p23):
    t = str(p23 or "").lower()
    return "ainda não tenho" in t or "mas ainda" in t


def resumo_texto(i):
    if not tem_projeto(i):
        return "sem projeto na LIE"
    partes = [f"{i['aprovados']} aprovado(s)" if i["aprovados"] else ""]
    if i["captado"] > 0:
        partes.append(f"captou R$ {i['captado']:,.0f}".replace(",", "."))
    if i["em_execucao"]:
        partes.append(f"{i['em_execucao']} em execução")
    if not executou(i):
        partes.append("sem captação")
    return " · ".join(x for x in partes if x)


def pontuar_lie_na_22(cnpj, decis=None):
    """False só quando a equipe decidiu não pontuar; sem decisão, vale a resposta (True)."""
    d = (decis if decis is not None else decisoes()).get(so_digitos(cnpj))
    return True if d is None else bool(d.get("pontuar", True))


def conferir(linhas, dados=None, decis=None):
    """linhas: iterável de dicts com cnpj, nome, p19 (pergunta 22) e p20_lie (pergunta 23).
    Devolve (nao_confirmadas, sem_projeto_mas_tem):
      nao_confirmadas: diz que executou, a LIE não mostra captação nem execução -> equipe decide
      sem_projeto_mas_tem: a 23 diz que não tem projeto, a LIE mostra projeto -> só informativo"""
    dados = dados or carregar()
    decis = decis if decis is not None else decisoes()
    nao_conf, diverge = [], []
    if not dados.get("p"):
        return nao_conf, diverge
    for r in linhas:
        i = info(r["cnpj"], dados)
        base = {**r, "lie": i, "texto": resumo_texto(i)}
        if marca_execucao(r.get("p19"), r.get("p20_lie")) and not executou(i):
            d = decis.get(so_digitos(r["cnpj"]))
            nao_conf.append({**base, "decisao": None if d is None else bool(d.get("pontuar"))})
        elif diz_sem_projeto(r.get("p20_lie")) and tem_projeto(i):
            diverge.append(base)
    return nao_conf, diverge
