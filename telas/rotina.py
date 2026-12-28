"""Rotina diária: situação do agendamento, fila de leitura e resumos de cada dia."""
import datetime as dt

import streamlit as st

from regras import liberacao, monitor, nuvem, rotina

HORARIOS = ("**18h** o sistema busca as inscrições do Wix e monta a fila de leitura · "
            "**19h** os documentos da fila são lidos no computador da Karine e salvos aqui · "
            "**22h30** o sistema consulta a Receita, confere a LIE e grava o resumo do dia.")


@st.cache_data(ttl=120, show_spinner=False)
def _fila():
    return rotina.ler_fila()


@st.cache_data(ttl=120, show_spinner=False)
def _resumos():
    return rotina.resumos()


def mostrar():
    topo, acoes = st.columns([3, 1], vertical_alignment="center")
    topo.title("Rotina diária")
    if acoes.button("Atualizar", icon=":material/refresh:"):
        _fila.clear()
        _resumos.clear()
        st.rerun()
    st.caption(HORARIOS)

    if not nuvem.ativo():
        st.warning("A rotina diária só funciona com os dados na nuvem.")
        return

    nivel, texto = monitor.consultar()
    getattr(st, nivel)(texto)
    trava = liberacao.estado()
    if trava.get("erro"):
        st.error(trava["erro"])
    elif not trava["liberada"]:
        st.warning("A leitura de documentos está bloqueada na tela Documentos: a fila não será lida.")

    try:
        fila, resumos = _fila(), _resumos()
    except nuvem.NuvemErro as erro:
        nuvem.parar_com_erro(erro)
        return

    st.subheader("Fila de leitura")
    if not fila:
        st.info("A fila ainda não foi montada. Ela aparece depois das 18h.")
    else:
        quando = dt.datetime.fromisoformat(fila["quando"]).astimezone(monitor.BR)
        itens = fila.get("itens") or []
        st.caption(f"Atualizada em {quando:%d/%m às %Hh%M} · {len(itens)} organização(ões) aguardando leitura"
                   + (f" · {fila['sem_documentos']} inscrita(s) ainda sem documentos enviados"
                      if fila.get("sem_documentos") else ""))
        if itens:
            st.dataframe([{"Organização": x["nome"], "Motivo": x["motivo"]} for x in itens],
                         hide_index=True, width="stretch")
        else:
            st.success("Nenhum documento esperando leitura.")

    st.subheader("Resumo do dia")
    if not resumos:
        st.info("Ainda não há resumo gravado. O primeiro aparece depois das 22h30.")
        return
    datas = list(resumos)
    escolha = st.selectbox("Dia", datas, format_func=rotina.data_br, label_visibility="collapsed")
    with st.container(border=True):
        st.markdown(resumos[escolha])
