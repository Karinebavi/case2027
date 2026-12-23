# -*- coding: utf-8 -*-
"""
Avisos de documentos num lugar só (pedido da Karine, 22/12/2026): quem precisa ser
avisada, quem reenviou depois do aviso e quem foi avisada e ainda não respondeu.
"""
import datetime as dt
import re

import pandas as pd
import streamlit as st

from regras.memoria import so_digitos

AVISAR, REENVIOU, ESPERANDO, RESOLVIDA = "avisar", "reenviou", "esperando", "resolvida"


def _data(txt):
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", str(txt or ""))
    if m:
        return dt.date(int(m[3]), int(m[2]), int(m[1]))
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", str(txt or ""))
    return dt.date(int(m[1]), int(m[2]), int(m[3])) if m else None


def grupos(docs, nomes, feitos, estado, hoje=None):
    """Separa as organizações em: avisar (tem pendência e nunca foi avisada), reenviou (foi avisada,
    os documentos foram lidos de novo depois e ainda há pendência: avisar de novo), esperando
    (avisada, sem leitura nova) e resolvida (avisada e já sem pendência)."""
    hoje = hoje or dt.date.today()
    saida = {AVISAR: [], REENVIOU: [], ESPERANDO: [], RESOLVIDA: []}
    for d, nome in nomes.items():
        info = docs.get(d) or {}
        pontos = info.get("pontos") or []
        aviso = feitos.get(d) or {}
        avisada = _data(aviso.get("avisada_em"))
        lida = _data(((estado.get(d) or {}).get("doc_leitura") or {}).get("data"))
        linha = {"dig": d, "nome": nome, "pontos": pontos, "resultado": info.get("resultado"),
                 "avisada": avisada, "por": aviso.get("avisada_por") or "", "lida": lida,
                 "dias": (hoje - avisada).days if avisada else None}
        if not avisada:
            if pontos:
                saida[AVISAR].append(linha)
        elif not pontos:
            saida[RESOLVIDA].append(linha)
        elif lida and lida > avisada:
            saida[REENVIOU].append(linha)
        else:
            saida[ESPERANDO].append(linha)
    for g in saida.values():
        g.sort(key=lambda l: (l["avisada"] or dt.date.min, l["nome"]))
    return saida


def _situacao(res):
    return {"NAO_APTO": "Não apta", "APTO_COM_AJUSTES": "Com ajustes"}.get(res, "")


def _br(d):
    return d.strftime("%d/%m") if d else ""


def resumo(dados, f):
    """(grupos, docs, nomes) das organizações com documentos em análise."""
    from regras import avisos
    from telas import _calculo
    docs = _calculo._docs(dados) or {}
    nao_elim = f[f["Situação"] != "Eliminada"]
    nomes = dict(zip(nao_elim["dig"], nao_elim["Entidade"]))
    return grupos(docs, nomes, avisos.carregar("documentos"), _calculo.estado()), docs, nomes


def tela(dados, f):
    from regras import avisos, contato
    from telas import _aviso, _calculo
    g, docs, nomes = resumo(dados, f)
    feitos = avisos.carregar("documentos")
    c = st.columns(3)
    c[0].metric("Precisa avisar", len(g[AVISAR]))
    c[1].metric("Reenviou depois do aviso", len(g[REENVIOU]), help="Leitura nova depois do aviso e ainda "
                "com pendência: avisar de novo com o que falta agora.")
    c[2].metric("Avisada, esperando resposta", len(g[ESPERANDO]))

    st.subheader("1. Precisa avisar", divider="gray")
    if g[AVISAR]:
        st.dataframe(pd.DataFrame([{"Organização": l["nome"], "Situação": _situacao(l["resultado"]),
                                    "O que pedir": "; ".join(l["pontos"])} for l in g[AVISAR]]),
                     hide_index=True, width="stretch")
    else:
        st.caption("Ninguém para avisar agora.")

    st.subheader("2. Reenviou depois do aviso", divider="gray")
    if g[REENVIOU]:
        st.dataframe(pd.DataFrame([{"Organização": l["nome"], "Avisada em": _br(l["avisada"]),
                                    "Lida de novo em": _br(l["lida"]), "Situação agora": _situacao(l["resultado"]),
                                    "O que ainda falta": "; ".join(l["pontos"])} for l in g[REENVIOU]]),
                     hide_index=True, width="stretch")
    else:
        st.caption("Nenhuma.")

    st.subheader("3. Avisada, esperando resposta", divider="gray")
    if g[ESPERANDO]:
        st.dataframe(pd.DataFrame([{"Organização": l["nome"], "Avisada em": _br(l["avisada"]), "Por": l["por"],
                                    "Há (dias)": l["dias"], "O que foi pedido": "; ".join(l["pontos"])}
                                   for l in g[ESPERANDO]]),
                     hide_index=True, width="stretch")
    else:
        st.caption("Nenhuma.")
    if g[RESOLVIDA]:
        with st.expander(f"Resolvidas depois do aviso · {len(g[RESOLVIDA])}"):
            st.dataframe(pd.DataFrame([{"Organização": l["nome"], "Avisada em": _br(l["avisada"]),
                                        "Situação agora": "Apta"} for l in g[RESOLVIDA]]),
                         hide_index=True, width="stretch")

    acao = g[AVISAR] + g[REENVIOU]
    if not acao:
        return
    st.subheader("Avisar agora", divider="gray")
    rotulo = {l["dig"]: l["nome"] + (" · avisar de novo" if l in g[REENVIOU] else "") for l in acao}
    if st.session_state.get("av_docs_org") not in rotulo:
        st.session_state.pop("av_docs_org", None)
    dig = st.selectbox("Organização", list(rotulo), format_func=rotulo.get, key="av_docs_org")
    linha = next(l for l in acao if l["dig"] == dig)
    for ponto in linha["pontos"]:
        st.markdown(f"- {ponto}")
    base = dados[dados["cnpj"].map(so_digitos) == dig]
    row = base.iloc[-1].to_dict() if len(base) else {}
    resp = str(row.get("responsavel") or "")
    corpo = contato.modelo_documentos_lidos(linha["nome"], linha["pontos"], resp,
                                            nao_apto=linha["resultado"] == "NAO_APTO")
    zap = contato.modelo_whatsapp_documentos(linha["nome"], linha["pontos"], resp)
    extra = {"cnpj": dig, "nome": linha["nome"]}
    _aviso.caixa_email(f"av_docs_{dig}", row, contato.ASSUNTO_DOCUMENTOS, corpo,
                       None if linha in g[REENVIOU] else feitos.get(dig),
                       lambda aviso, d=dig: (avisos.marcar("documentos", d, {**aviso, **extra}),
                                             _calculo._externos.clear()),
                       whatsapp=zap)
