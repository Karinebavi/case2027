"""Resumo operacional e atalhos para o trabalho do dia."""
import datetime as dt

import streamlit as st

from regras import atualizacao, liberacao, monitor
from telas import _calculo, _ui


def sinal():
    nivel, texto = monitor.consultar()
    getattr(st, nivel)("Rotina diária · " + texto)
    trava = liberacao.estado()
    if trava.get("erro"):
        st.error(trava["erro"])
    else:
        st.caption("Autorização de leitura · " + ("Liberada" if trava["liberada"] else "Bloqueada"))


def mostrar():
    st.title("Visão do dia")
    st.caption(_ui.contexto())
    sinal()
    ultima = atualizacao.ultima()
    if ultima and ultima.get("quando"):
        hora = dt.datetime.fromisoformat(ultima["quando"]).astimezone(monitor.BR)
        if ultima.get("ok"):
            st.caption(f"Última importação do Wix em {hora:%d/%m às %Hh%M} · {ultima.get('novas', 0)} novas inscrições")
        else:
            st.warning(f"Falha na importação do Wix em {hora:%d/%m às %Hh%M}. Confira Inscrições.")
    else:
        st.caption("Wix · Ainda não há confirmação de importação disponível.")
    if st.button("Atualizar dados salvos", icon=":material/refresh:",
                 help="Relê a base e o processo. Não executa leitura por IA."):
        from telas import importar
        importar._carregar_base_para_sessao()
        st.session_state.pop("processo", None)
        _calculo._externos.clear()
        st.rerun()
    dados = st.session_state.get("dados")
    if dados is None or not len(dados) or not st.session_state.get("mapa_ok"):
        st.page_link(_ui.PAGINAS[1], label="Abrir inscrições")
        return
    f = _calculo.funil_df(dados, st.session_state["mapa"], st.session_state.get("vagas", 10), 30)
    ativas = f[f["Status"] != "Eliminada"]
    docs = _calculo._docs(dados)
    from telas import _conferir
    conferir = _conferir.da_equipe(docs, ativas["dig"])
    cards = st.columns(3)
    for col, label, n in zip(cards, ["Com posição", "Sem posição", "Eliminadas"],
                             [ativas["Posição"].count(), ativas["Posição"].isna().sum(), len(f)-len(ativas)]):
        with col.container(border=True):
            st.metric(label, int(n))
    est = _calculo.estado()
    sem_analise = sum(1 for dig in ativas["dig"] if (docs.get(dig) or {}).get("resultado") == "NAO_LIDA")
    apenas_ocr = sum(1 for dig in ativas["dig"] if (docs.get(dig) or {}).get("resultado") == "NAO_LIDA"
                     and est.get(dig, {}).get("doc_auto") and not (est[dig].get("doc_leitura") or {}).get("leitura"))
    if sem_analise:
        st.warning(f"{sem_analise} sem análise documental concluída · {apenas_ocr} só com leitura preliminar. "
                   "Abra a fila para verificar os anexos disponíveis.")
    st.subheader("Próximas ações")
    for nome, filtro, ajuda in [
        ("Conferir com a equipe", "Conferir", f"{len(conferir)} com pendência exclusiva de conferência"),
        ("Ver fila de leitura", "Na fila", "Verifique anexos novos e reenvios do Wix"),
        ("Acompanhar pendências", "Sem posição", "Veja quem ainda não tem posição e o motivo"),
    ]:
        c, d = st.columns([2, 3], vertical_alignment="center")
        if c.button(nome, width="stretch"):
            st.session_state["_abrir_filtro"] = filtro
            st.switch_page(_ui.PAGINAS[3])
        d.caption(ajuda)
    st.page_link(_ui.PAGINAS[2], label="Abrir ranking e avisos", icon=":material/leaderboard:")
