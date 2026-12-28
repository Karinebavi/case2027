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
    topo, acoes = st.columns([3, 2], vertical_alignment="center")
    topo.title("Visão do dia")
    with acoes.container(horizontal=True, horizontal_alignment="right"):
        atualizar = st.button("Atualizar", icon=":material/refresh:", help="Reler a base e os anexos, sem executar IA.")
        with st.popover("Rotina", icon=":material/schedule:"):
            sinal()
            st.caption("O histórico do agendador é independente das leituras feitas pela equipe.")
            if _ui.PAGINAS and 8 in _ui.PAGINAS:
                st.page_link(_ui.PAGINAS[8], label="Abrir a rotina diária", icon=":material/schedule:")
    ultima = atualizacao.ultima()
    if ultima and ultima.get("quando"):
        hora = dt.datetime.fromisoformat(ultima["quando"]).astimezone(monitor.BR)
        if ultima.get("ok"):
            st.caption(f"Última importação do Wix em {hora:%d/%m às %Hh%M} · {ultima.get('novas', 0)} novas inscrições")
        else:
            st.warning(f"Falha na importação do Wix em {hora:%d/%m às %Hh%M}. Confira Inscrições.")
    else:
        st.caption("Wix · Ainda não há confirmação de importação disponível.")
    if atualizar:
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
    conferir = [d for d in ativas["dig"] if docs.get(d, {}).get("confira")]
    cards = st.columns(3)
    for col, label, n in zip(cards, ["Com posição", "Sem posição", "Eliminadas"],
                             [ativas["Posição"].count(), ativas["Posição"].isna().sum(), len(f)-len(ativas)]):
        col.metric(label, int(n))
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
        st.warning("Não foi possível consultar os anexos no Wix. Atualize para tentar novamente.")
    elif fila:
        st.warning(f"{fila} aguardando análise, incluindo {reenvios} reenvios.")
    else:
        st.caption(":material/check_circle: Fila de leitura em dia" +
                   (f" · {recentes.count(max(recentes))} leituras de {max(recentes):%d/%m/%Y}" if recentes else ""))
    sem_analise = sum(1 for dig in ativas["dig"] if (docs.get(dig) or {}).get("resultado") == "NAO_LIDA")
    apenas_ocr = sum(1 for dig in ativas["dig"] if (docs.get(dig) or {}).get("resultado") == "NAO_LIDA"
                     and est.get(dig, {}).get("doc_auto") and not (est[dig].get("doc_leitura") or {}).get("leitura"))
    if sem_analise:
        st.warning(f"{sem_analise} sem análise documental concluída · {apenas_ocr} só com leitura preliminar. "
                   "Abra a fila para verificar os anexos disponíveis.")
    st.subheader("O que fazer agora")
    tarefas = [
        ("Ver pendências", "Sem posição", int(ativas["Posição"].isna().sum()), "sem posição no Ranking"),
        ("Conferir documentos", "Conferir", len(conferir), "com itens para a equipe conferir"),
        ("Abrir fila", "Na fila", fila if wix_ok else None, "aguardando leitura"),
    ]
    for nome, filtro, quantidade, ajuda in tarefas:
        if quantidade == 0:
            continue
        c, d = st.columns([2, 3], vertical_alignment="center")
        if c.button(nome, width="stretch"):
            st.session_state["_abrir_filtro"] = filtro
            st.switch_page(_ui.PAGINAS[3])
        d.caption(f"{quantidade} {ajuda}" if quantidade is not None else "Consulta indisponível")
    st.page_link(_ui.PAGINAS[2], label="Consultar classificação e avisos", icon=":material/leaderboard:")
