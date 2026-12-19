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
        from telas import importar, documental
        documental._envios_wix.clear()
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
    from telas import documental
    wix_ok, _, ligacoes = documental.vinculos(dados, f)
    fila, reenvios, recentes = 0, 0, []
    for dig in ativas["dig"]:
        reg = est.get(dig, {})
        leitura = reg.get("doc_leitura") or {}
        if leitura.get("leitura"):
            try:
                recentes.append(dt.datetime.strptime(leitura["data"], "%d/%m/%Y").date())
            except (KeyError, ValueError, TypeError):
                pass
        envio = (ligacoes.get(dig) or (None, None))[0]
        if envio and monitor.precisa_ler(reg, documental._versao(envio), True):
            fila += 1
            if leitura.get("leitura"):
                reenvios += 1
    if not wix_ok:
        st.warning("Fila não confirmada. A consulta de anexos do Wix está indisponível.")
    elif fila:
        st.warning(f"{fila} na fila de análise · {reenvios} reenvios após leitura completa.")
    else:
        st.success("Fila de leitura em dia · Nenhum envio aguardando análise estruturada.")
    if recentes:
        dia = max(recentes)
        st.caption(f"Últimas leituras em {dia:%d/%m/%Y} · {recentes.count(dia)} registros dessa data. "
                   "O fim da leitura não significa aprovação da equipe.")
    with st.popover("Monitor da rotina diária", icon=":material/schedule:"):
        sinal()
        st.caption("O agendamento é acompanhado separadamente da fila de anexos. "
                   "Uma leitura feita pela equipe não registra o fechamento da rotina.")
    sem_analise = sum(1 for dig in ativas["dig"] if (docs.get(dig) or {}).get("resultado") == "NAO_LIDA")
    apenas_ocr = sum(1 for dig in ativas["dig"] if (docs.get(dig) or {}).get("resultado") == "NAO_LIDA"
                     and est.get(dig, {}).get("doc_auto") and not (est[dig].get("doc_leitura") or {}).get("leitura"))
    if sem_analise:
        st.warning(f"{sem_analise} sem análise documental concluída · {apenas_ocr} só com leitura preliminar. "
                   "Abra a fila para verificar os anexos disponíveis.")
    st.subheader("Próximas ações")
    for nome, filtro, ajuda in [
        ("Conferir com a equipe", "Conferir", f"{len(conferir)} com pendência exclusiva de conferência"),
        ("Ver fila de leitura", "Na fila", f"{fila} aguardando análise" if wix_ok else "Consulta indisponível"),
        ("Acompanhar pendências", "Sem posição", "Veja quem ainda não tem posição e o motivo"),
    ]:
        c, d = st.columns([2, 3], vertical_alignment="center")
        if c.button(nome, width="stretch"):
            st.session_state["_abrir_filtro"] = filtro
            st.switch_page(_ui.PAGINAS[3])
        d.caption(ajuda)
    st.page_link(_ui.PAGINAS[2], label="Abrir ranking e avisos", icon=":material/leaderboard:")
