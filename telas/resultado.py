# -*- coding: utf-8 -*-
"""
Tela 2 — Ranking (pontuação e classificação)
===========================================
UMA lista só: todas as organizações, com a nota, a situação, TODOS os problemas
(eliminatórias, CNPJ inválido/repetido, campo em branco, avisos) na mesma linha e
todas as respostas do formulário — para ver por que uma subiu e outra não.

- Eliminada (Regulamento 8.1): respondeu "Não" numa das perguntas 14 a 19 ou abriu o
  CNPJ depois de 01/03/2026. Continua visível, com a nota e o motivo, sem posição.
- Documentos (desde 08/12/2026 não há mais Fase 2 separada): a análise documental é requisito
  de todas e entra aqui. Só a APTA nos documentos ganha posição; as demais ficam "Pendente
  (documentos)" ou "Aguardando leitura", com o motivo e o aviso (e-mail/WhatsApp) na linha.
- Clicando em UMA linha: a ficha completa. Em DUAS ou mais: comparação lado a lado.
"""
import pandas as pd
import streamlit as st

from base import campos as campos_def
from telas import _calculo, _ui
from regras import coerencia, validacao, exportacao
import tema
from regras import pontuacao
from regras.memoria import so_digitos


@st.cache_data(show_spinner=False)
def _conferencia(dados, mapa):
    return pontuacao.conferencia(dados, mapa)


PENDENTES = ["Pendente (documentos)", "Aguardando leitura"]
SITUACOES = ["Classificada", "Fila de espera"] + PENDENTES + ["Eliminada"]
CORES_SITUACAO = {k: f"background-color:{bg};color:{fg}" for k, (bg, fg) in tema.SEMAFORO.items()}
CORES_SITUACAO.update({"Pendente (documentos)": "background-color:#FDEBD3;color:#8A4B08",
                       "Aguardando leitura": "background-color:#ECECEC;color:#555555"})
# Resultado da análise documental (regras/doc_status.py), em palavra e cor
DOC_ROTULO = {"APTO": "Apta", "APTO_COM_AJUSTES": "Com ajustes", "NAO_APTO": "Não apta", "NAO_LIDA": "Não lida",
              "ELIMINADA": "Eliminada"}
DOC_COR = {"Apta": "background-color:#E4F1E8;color:#1B5E20;font-weight:600",
           "Com ajustes": "background-color:#FBF1DD;color:#7A5412;font-weight:600",
           "Não apta": "background-color:#F6E4E4;color:#8A2A2A;font-weight:600",
           "Eliminada": "background-color:#F6E4E4;color:#8A2A2A;font-weight:600",
           "Não lida": "background-color:#ECECEC;color:#555555"}
BLOCO_COL = {"b1": "Elaboração", "b2": "Execução", "b3": "Equipe", "b4": "Receita",
             "b5": "Infra adm.", "b6": "Infra esp.", "b7": "Digital"}
# Respostas que viram colunas, NA ORDEM E COM O NÚMERO do formulário do Wix
# (www.case.org.br/inscricoes2027). Ficam de fora os contatos pessoais (estão na tela
# Selecionadas) e o que já aparece no começo da linha (nome, CNPJ, cidade, UF).
_FORA = {"responsavel", "email", "whatsapp", "cnpj", "nome_entidade", "cidade", "uf",
         "email_institucional", "presidente"}
_ROTULO = {k: r for _g, k, r, _o, _d in campos_def.CAMPOS}


def _ordem(num):
    a, _, b = num.partition(".")
    return int(a), int(b or 0)


# (chave, "21. Elaboração — ...", coluna do bloco de nota ou None)
RESPOSTAS = sorted(((k, f"{n}. {_ROTULO[k]}", campos_def.BLOCO_DA_PERGUNTA.get(k))
                    for k, n in campos_def.NUMERO_FORMULARIO.items() if k not in _FORA),
                   key=lambda x: _ordem(campos_def.NUMERO_FORMULARIO[x[0]]))


def _col_pontos(chave):
    return f"{campos_def.NUMERO_FORMULARIO[chave]} · pontos"


def _refizeram(dados, feitos, f):
    """Avisadas que mandaram inscrição nova depois do aviso (mesmo CNPJ, outro envio).
    A base já fica com a última: aqui só mostramos o resultado da requalificação."""
    from regras.cnpj import _chave
    ids = {_chave(r) for _, r in dados.iterrows()}
    por_cnpj = {so_digitos(r.get("cnpj", "")): r for _, r in dados.iterrows()}
    sit = {d: (s, n) for d, s, n in zip(f["dig"], f["Situação"], f["Nota"])}
    saida = []
    for k, aviso in feitos.items():
        d = so_digitos(aviso.get("cnpj", ""))
        atual = por_cnpj.get(d)
        if k in ids or not d or atual is None:
            continue  # ainda é a inscrição avisada (não refez) ou não achamos a organização
        saida.append({"nome": str(atual.get("nome_entidade") or aviso.get("nome") or "—").strip(),
                      "quando": str(atual.get("data_envio") or "")[:10], "combina": not coerencia.checar(atual),
                      "situacao": sit.get(d, ("—", None))[0], "nota": sit.get(d, ("—", None))[1], "cnpj": d})
    return saida


def _respostas_que_nao_combinam(dados, f, ordem):
    """21/22 marcam a Lei de Incentivo ao Esporte e a 23 diz "Ainda não tenho projeto na LIE":
    a equipe escolhe a organização e manda o e-mail ou o WhatsApp pedindo confirmação (ou nova inscrição).
    Quem refaz a inscrição é requalificado sozinho (vale a última) e aparece em "Refizeram"."""
    from regras import avisos, contato
    from regras.cnpj import _chave
    from telas import _aviso
    itens = [(_chave(r), r) for _, r in dados.iterrows() if coerencia.checar(r)]
    feitos = avisos.carregar("coerencia_lie")
    refeitas = _refizeram(dados, feitos, f)
    if not itens and not refeitas:
        return
    pendentes = sum(1 for k, _ in itens if not (feitos.get(k) or {}).get("avisada_em"))
    titulo = f"{next(ordem)}. Confirmar as respostas 21/22 × 23 · {len(itens)}"
    if pendentes:
        titulo += f" · {pendentes} sem aviso"
    if refeitas:
        titulo += f" · {len(refeitas)} refizeram a inscrição"
    with st.expander(titulo, icon=":material/rule:"):
        st.caption("Marcaram a Lei de Incentivo ao Esporte na pergunta 21 ou 22, mas na 23 responderam "
                   "“Ainda não tenho projeto na LIE”. Não muda a nota: peça para confirmarem e, se marcaram "
                   "errado, para refazerem a inscrição (vale a mais recente).")
        if refeitas:
            st.markdown("**Refizeram a inscrição depois do aviso** (o Ranking já usa a inscrição nova)")
            for x in refeitas:
                nota = f", nota {int(x['nota'])}" if x["nota"] is not None and str(x["nota"]) != "nan" else ""
                if x["combina"]:
                    st.success(f"**{x['nome']}** · refez em {x['quando'][8:10]}/{x['quando'][5:7]}: agora combina "
                               f"— requalificada ({x['situacao']}{nota}).", icon=":material/task_alt:")
                else:
                    st.warning(f"**{x['nome']}** · refez em {x['quando'][8:10]}/{x['quando'][5:7]}, mas ainda não "
                               f"combina ({x['situacao']}{nota}).", icon=":material/warning:")
        if not itens:
            return
        refez_cnpj = {x["cnpj"] for x in refeitas if not x["combina"]}
        rotulos = {k: (f"{str(r.get('nome_entidade') or '—').strip()}{_aviso.titulo_espera(feitos.get(k))}"
                       + (" · refez e ainda não combina" if so_digitos(r.get("cnpj", "")) in refez_cnpj else ""))
                   for k, r in itens}
        k = st.selectbox("Organização", list(rotulos), format_func=rotulos.get, key="coerencia_org")
        linha = dict(itens)[k]
        perguntas = coerencia.perguntas_marcadas(linha)
        for n, chave in (("21", "p18"), ("22", "p19"), ("23", "p20_lie")):
            st.markdown(f"**{n}.** {str(linha.get(chave) or '—').strip()}")
        nome = str(linha.get("nome_entidade") or "sua organização").strip()
        corpo = contato.modelo_coerencia_lie(nome, perguntas, str(linha.get("p20_lie") or ""),
                                             str(linha.get("responsavel") or ""), coerencia.LINK_FORMULARIO)
        zap = contato.modelo_whatsapp_coerencia_lie(nome, perguntas, str(linha.get("p20_lie") or ""),
                                                    str(linha.get("responsavel") or ""),
                                                    coerencia.LINK_FORMULARIO, contato.PRAZO_REINSCRICAO)
        # o CNPJ e o nome vão junto do aviso: é por eles que reconhecemos a inscrição nova
        extra = {"cnpj": so_digitos(linha.get("cnpj", "")), "nome": nome}
        _aviso.caixa_email(f"coer_{k}", linha, contato.ASSUNTO_COERENCIA, corpo, feitos.get(k),
                           lambda aviso, k=k: avisos.marcar("coerencia_lie", k, {**aviso, **extra}),
                           whatsapp=zap)


_DECIDIR, _ACEITAR, _MANTER, _INFO = "A decidir", "Aceitar sugestão", "Manter resposta", "Só informativo"


def _tabela_sugestoes(dados, f):
    """Segunda tabela do Ranking (pedido da Karine, 09/12/2026): uma linha por organização com o que ela
    MARCOU (21, 22 e 23), o que a LIE federal mostra pelo CNPJ, a sugestão e o efeito na nota. A equipe
    decide só onde a nota muda (pergunta 22); o resto é informativo. Eliminadas ficam fora.
    Devolve (tabela ou None, base da LIE)."""
    from regras import lie
    base = lie.carregar()
    elim = {so_digitos(c) for c, s in zip(f["CNPJ"], f["Status"]) if s == "Eliminada"}
    vivas = {so_digitos(r.get("cnpj", "")): r for _, r in dados.iterrows()
             if so_digitos(r.get("cnpj", "")) not in elim}
    linhas = [{"cnpj": d, "nome": str(r.get("nome_entidade") or "").strip(), "p19": r.get("p19", ""),
               "p20_lie": r.get("p20_lie", "")} for d, r in vivas.items()]
    nao_conf, diverge = lie.conferir(linhas, base)
    por_org = {}

    def item(d):
        if d not in por_org:
            r = vivas[d]
            i = lie.info(d, base)
            por_org[d] = {"_cnpj": d, "_decide": False, "Organização": str(r.get("nome_entidade") or "").strip(),
                          "22 · executou": str(r.get("p19") or "").strip() or "—",
                          "23 · situação na LIE": str(r.get("p20_lie") or "").strip() or "—",
                          "Na LIE federal": lie.resumo_texto(i) + (f" (nº {i['numeros']})" if i["numeros"] else ""),
                          "_sug": [], "Nota da 22": "não muda", "Decisão": _INFO,
                          "21 · elaborou": str(r.get("p18") or "").strip() or "—"}
        return por_org[d]

    for x in nao_conf:
        o = item(x["cnpj"])
        p22 = o["22 · executou"]
        n = pontuacao._conta_mecanismos(p22)
        com, sem = pontuacao._nota_mecanismo(n), pontuacao._nota_mecanismo(max(n - 1, 0))
        if "Esporte" in p22:
            o["_sug"].append("Tirar a LIE da 22 (pode ser lei estadual: confirme)")
            if com != sem:
                o.update({"_decide": True, "Nota da 22": f"{com} → {sem}",
                          "Decisão": {True: _MANTER, False: _ACEITAR}.get(x["decisao"], _DECIDIR)})
        else:
            o["_sug"].append("Conferir a 23: diz que executou e a LIE não mostra")
    for x in diverge:
        item(x["cnpj"])["_sug"].append("Corrigir a 23: tem projeto na LIE")
    for d, r in vivas.items():
        if coerencia.checar(r):
            n = " e ".join(coerencia.perguntas_marcadas(r))
            item(d)["_sug"].append(f"Confirmar com a organização: {n} marca(m) a LIE e a 23 diz que não tem projeto")
    if not por_org:
        return None, base
    tab = pd.DataFrame(por_org.values())
    tab["Sugestão"] = tab["_sug"].map(" · ".join)
    return tab.sort_values(["_decide", "Organização"], ascending=[False, True]).reset_index(drop=True), base


def _sugestoes(dados, f):
    from regras import lie
    tab, base = _tabela_sugestoes(dados, f)
    if tab is None:
        return
    a_decidir = int((tab["Decisão"] == _DECIDIR).sum())
    st.subheader(f"Sugestões de mudanças · {len(tab)}" + (f" · {a_decidir} a decidir" if a_decidir else ""),
                 anchor="sugestoes")
    fontes = base.get("fontes", {})
    st.caption("Uma linha por organização (não eliminadas), com o que ela marcou. LIE federal pelo CNPJ: aprovados até "
               f"{fontes.get('aptos_ate', '?')}, captação até {fontes.get('doacoes_ate', '?')} (o painel oficial "
               "parou nessa data). Só a pergunta 22 muda a nota: escolha “Aceitar sugestão” (tira a LIE) ou "
               "“Manter resposta”; sem escolha, vale a resposta da organização. Passe o mouse num texto cortado "
               "para ler inteiro.")
    cols = ["Organização", "22 · executou", "23 · situação na LIE", "Na LIE federal", "Sugestão", "Nota da 22",
            "Decisão", "21 · elaborou"]
    vis = tab[cols]
    largo = {c: st.column_config.TextColumn(c, width="large") for c in
             ("22 · executou", "23 · situação na LIE", "Sugestão", "21 · elaborou")}
    editado = st.data_editor(
        vis, hide_index=True, width="stretch", key="sugestoes_tabela",
        height=min(36 * (len(vis) + 1) + 4, 420),
        disabled=[c for c in cols if c != "Decisão"],
        column_config={**largo,
                       "Organização": st.column_config.TextColumn("Organização", width="medium", pinned=True),
                       "Na LIE federal": st.column_config.TextColumn("Na LIE federal", width="medium"),
                       "Nota da 22": st.column_config.TextColumn("Nota da 22", width="small"),
                       "Decisão": st.column_config.SelectboxColumn(
                           "Decisão", options=[_DECIDIR, _ACEITAR, _MANTER, _INFO], required=True, width="small",
                           help="Só vale nas linhas em que a nota da 22 muda.")})
    mudou = False
    for i in tab.index:
        novo, antigo = editado.at[i, "Decisão"], tab.at[i, "Decisão"]
        if novo == antigo or not tab.at[i, "_decide"] or novo == _INFO:
            continue
        lie.decidir(tab.at[i, "_cnpj"], {_ACEITAR: False, _MANTER: True}.get(novo),
                    quem=st.session_state.get("usuario", ""))
        mudou = True
    if mudou:
        st.toast("Decisão salva. A nota foi refeita.")
        st.rerun()


def _a_resolver(dados, f, com_docs):
    """Quadro "A resolver" (pedido da Karine, 15/12/2026): UMA lista numerada, na ordem de ação,
    todos os passos no mesmo formato e cada um resolvido ali mesmo — inclusive a conferência
    visual dos documentos, sem ir para a tela Documentos."""
    ordem = iter(range(1, 20))
    if st.session_state.get("_rk_msg"):
        st.success(st.session_state.pop("_rk_msg"))
    docs, nomes = {}, {}
    if com_docs:
        docs = _calculo._docs(dados) or {}
        pend = f[f["Situação"] == "Pendente (documentos)"]
        nomes = dict(zip(pend["dig"], pend["Entidade"]))
        _conferir_documentos(dados, f, docs, nomes, ordem)
        _avisar_documentos(dados, docs, nomes, ordem)
    _respostas_que_nao_combinam(dados, f, ordem)
    _passo_sugestoes(dados, f, ordem)
    if next(ordem) == 1:
        st.caption("Nada a resolver agora.")
    if com_docs:
        _cartao_outra_data(docs, nomes)


def _baixar_documentos(dados, f, dig):
    """Documentos de UMA organização, direto do Wix (ficam só na sessão). None se não achar."""
    from regras import wix
    envios = wix.envios_com_documentos()
    ids = {so_digitos(c): str(i or "") for c, i in zip(dados.get("cnpj", []), dados.get("id_envio", []))}
    # liga considerando a base inteira, como na tela Documentos (cada envio fica com UMA organização)
    lig = wix.ligar(envios, [{"chave": d, "id_envio": ids.get(d, ""), "cnpj": d, "emails": [], "nome": n}
                             for d, n in zip(f["dig"], f["Entidade"])]) if envios else {}
    envio, _ = lig.get(dig, (None, None))
    return wix.baixar_envio(envio) if envio else None


def _conferir_documentos(dados, f, docs, nomes, ordem):
    """Só falta a equipe olhar o documento ("confira visualmente"): ver onde olhar, abrir e aprovar aqui."""
    from regras import processo
    from telas import documental
    equipe = [d for d in nomes if str((docs.get(d) or {}).get("motivo", "")).startswith("Conferência da equipe")]
    if not equipe:
        return
    with st.expander(f"{next(ordem)}. Conferir os documentos (equipe) · {len(equipe)}", icon=":material/visibility:"):
        st.caption("A leitura não teve certeza de um carimbo ou de um número de registro. Nada é pedido à "
                   "organização: veja o que conferir, abra o documento aqui e aprove.")
        dig = st.selectbox("Organização", equipe, format_func=nomes.get, key="rk_conferir_org")
        st.markdown("**O que conferir**")
        for item in (docs.get(dig) or {}).get("confira") or []:
            st.markdown(f"- {item}")
        arquivos = st.session_state.get(f"_rk_arq_{dig}")
        if arquivos is None:
            if st.button("Abrir os documentos", icon=":material/folder_open:", key=f"rk_abrir_{dig}"):
                with st.spinner("Baixando os documentos do Wix..."):
                    try:
                        st.session_state[f"_rk_arq_{dig}"] = _baixar_documentos(dados, f, dig) or {}
                    except Exception as erro:
                        print(f"[resultado] documentos do Wix ({type(erro).__name__})")
                        st.session_state[f"_rk_arq_{dig}"] = {}
                st.rerun()
        elif not any(arquivos.values()):
            st.warning("Não consegui abrir os documentos desta organização agora. Tente de novo ou use a tela "
                       "Documentos.")
            if st.button("Tentar de novo", key=f"rk_denovo_{dig}"):
                st.session_state.pop(f"_rk_arq_{dig}", None)
                st.rerun()
        else:
            # estatuto e ata primeiro: é neles que ficam os carimbos a conferir
            ordem_docs = {g: arquivos.get(g, []) for g in ("estatuto", "ata", "cartao_cnpj")}
            documental._visualizar(ordem_docs, f"rk{dig}")
        c = st.columns([2, 1], vertical_alignment="center")
        conferi = c[0].checkbox("Conferi no documento e está certo", key=f"rk_conferi_{dig}")
        if c[1].button("Aprovar", type="primary", icon=":material/check:", width="stretch",
                       key=f"rk_aprovar_{dig}", disabled=not conferi):
            reg = processo.registro(_calculo.estado(), dig)
            reg["doc_status"] = "aprovada"
            reg["doc_check"] = {k: True for k, _ in documental._TODAS}
            _calculo.salvar_estado()
            st.session_state.pop(f"_rk_arq_{dig}", None)
            st.session_state["_rk_msg"] = f"{nomes[dig]}: aprovada nos documentos. Já entra no Ranking com posição."
            st.rerun()
        st.caption("Se o documento não confere, abra a organização na tela Documentos para pedir a correção.")


def _avisar_documentos(dados, docs, nomes, ordem):
    """Aviso por e-mail/WhatsApp com o que falta nos documentos (e o prazo da nova inscrição)."""
    from regras import avisos, contato
    from telas import _aviso
    com_pontos = [d for d in nomes if (docs.get(d) or {}).get("pontos")]
    if not com_pontos:
        return
    feitos = avisos.carregar("documentos")
    sem_aviso = sum(1 for d in com_pontos if not (feitos.get(d) or {}).get("avisada_em"))
    titulo = f"{next(ordem)}. Avisar as pendentes nos documentos · {len(com_pontos)}"
    if sem_aviso:
        titulo += f" · {sem_aviso} sem aviso"
    with st.expander(titulo, icon=":material/forward_to_inbox:"):
        st.caption("O e-mail e a mensagem de WhatsApp vêm prontos com o que falta nos documentos e o prazo "
                   f"da nova inscrição ({contato.PRAZO_REINSCRICAO}). Confira, edite se quiser e envie. "
                   "Depois marque como avisada: o aviso aparece na coluna Pendência.")
        rotulos = {d: f"{nomes[d]}{_aviso.titulo_espera(feitos.get(d))}" for d in com_pontos}
        dig = st.selectbox("Organização", com_pontos, format_func=rotulos.get, key="ranking_avisar_docs")
        info = docs.get(dig) or {}
        pontos = info.get("pontos") or []
        for ponto in pontos:
            st.markdown(f"- {ponto}")
        base = dados[dados["cnpj"].map(so_digitos) == dig]
        row = base.iloc[-1].to_dict() if len(base) else {}
        resp = str(row.get("responsavel") or "")
        corpo = contato.modelo_documentos_lidos(nomes[dig], pontos, resp,
                                                nao_apto=info.get("resultado") == "NAO_APTO")
        zap = contato.modelo_whatsapp_documentos(nomes[dig], pontos, resp)
        extra = {"cnpj": dig, "nome": nomes[dig]}
        _aviso.caixa_email(f"rk_docs_{dig}", row, contato.ASSUNTO_DOCUMENTOS, corpo, feitos.get(dig),
                           lambda aviso, d=dig: (avisos.marcar("documentos", d, {**aviso, **extra}),
                                                 _calculo._externos.clear()),
                           whatsapp=zap)


def _passo_sugestoes(dados, f, ordem):
    """Sugestões da LIE em que a nota muda e ninguém decidiu ainda: leva à tabela, logo abaixo do Ranking."""
    try:
        tab, _ = _tabela_sugestoes(dados, f)
    except Exception as erro:  # nunca derruba o Ranking
        print(f"[resultado] sugestões ({type(erro).__name__})")
        return
    if tab is None:
        return
    a_decidir = tab[tab["Decisão"] == _DECIDIR]
    if a_decidir.empty:
        return
    with st.expander(f"{next(ordem)}. Decidir as sugestões da LIE · {len(a_decidir)}", icon=":material/edit_note:"):
        st.caption("Organizações em que a nota da pergunta 22 muda conforme a decisão. Na tabela Sugestões de "
                   "mudanças, clique duas vezes na coluna Decisão e escolha Aceitar sugestão ou Manter resposta.")
        for _, r in a_decidir.iterrows():
            st.markdown(f"- {r['Organização']}: nota da 22 {r['Nota da 22']}")
        st.markdown("[Ir para a tabela de sugestões](#sugestoes)")


def _cartao_outra_data(docs, nomes):
    """Cartão CNPJ de outro dia: a rotina diária consulta a Receita sozinha; o botão fica para quem tem pressa."""
    from regras import receita
    cartao = [d for d in nomes if (docs.get(d) or {}).get("cartao_data")]
    if not cartao:
        return
    cols = st.columns([4, 1], vertical_alignment="center")
    cols[0].caption(f"Cartão CNPJ de outra data · {len(cartao)}: a rotina diária consulta a Receita sozinha "
                    "(a consulta vale como cartão novo). Se tiver pressa, consulte agora.")
    if cols[1].button("Consultar agora", icon=":material/travel_explore:", type="tertiary", key="consultar_receita"):
        with st.spinner(f"Consultando {len(cartao)} CNPJ na Receita..."):
            r = receita.consultar(cartao, quem=st.session_state.get("usuario", ""))
        _calculo._externos.clear()
        sem = [nomes[d] for d, v in r.items() if not v]
        st.session_state["_rk_msg"] = (f"Consulta na Receita feita: {len(r) - len(sem)} de {len(r)}."
                                       + (f" Sem resposta: {', '.join(sem)}." if sem else ""))
        st.rerun()


def mostrar():
    _ui.cabecalho(2, "Todas as organizações numa lista só: nota, situação, problemas e todas as respostas. "
                     "Clique numa linha para a ficha; em duas ou mais, para comparar.")

    dados = st.session_state.get("dados")
    if dados is None or not st.session_state.get("mapa_ok"):
        st.info("Ainda não há inscrições. Elas chegam sozinhas do Wix na etapa Inscrições.")
        return

    mapa = st.session_state["mapa"]
    if "vagas" not in st.session_state:
        from regras import vagas as _vagas
        st.session_state["vagas"] = _vagas.carregar()
    vagas = int(st.session_state["vagas"])
    pool_size = int(st.session_state.get("pool_fase2", 30))  # sem efeito com os documentos no Ranking

    f = _calculo.funil_df(dados, mapa, vagas, pool_size).copy()
    f["dig"] = f["CNPJ"].map(so_digitos)
    com_docs = "Documentos" in f.columns

    # Problemas numa coluna só: eliminatórias e avisos (Motivo) + pendências da base
    v = validacao.validar(dados, mapa)
    da_base = {so_digitos(c): p for c, p in zip(v["pendencias"]["CNPJ"], v["pendencias"]["Problema"])}
    # + respostas que não combinam (21/22 marcam a LIE e a 23 diz "ainda não tenho projeto")
    nao_combina = {so_digitos(r.get("cnpj", "")): coerencia.checar(r) for _, r in dados.iterrows()}
    f["Problemas"] = [" · ".join(x for x in [str(m or "").strip(), da_base.get(d, ""),
                                             "; ".join(nao_combina.get(d) or [])] if x)
                      for m, d in zip(f["Motivo"], f["dig"])]
    eliminada = f["Status"] == "Eliminada"

    total = len(f)
    pendente = f["Situação"].isin(PENDENTES)
    c = st.columns(5)
    c[0].metric("Inscrições", total)
    c[1].metric("Aptas (com posição)", int(f["Posição"].notna().sum()),
                help="Não eliminadas e APTAS na análise dos documentos: só elas ganham posição no Ranking.")
    c[2].metric("Pendentes (documentos)", int(pendente.sum()),
                help="Não eliminadas, mas com documentos a resolver (com ajustes, não apta) ou ainda não lidos. "
                     "Ficam sem posição até ficarem aptas (por exemplo, com uma nova inscrição até 15/01/2027).")
    c[3].metric("Eliminadas", int(eliminada.sum()),
                help="Responderam \"Não\" numa das perguntas 14 a 19, abriram o CNPJ depois de 01/03/2026 "
                     "(Regulamento 8.1) ou o estatuto não tem esporte nas finalidades. Ficam visíveis, "
                     "sem posição e sem aviso.")
    c[4].metric("Com problema", int(((f["Problemas"] != "") & ~eliminada).sum()),
                help="Não eliminadas, mas com algo a conferir: CNPJ inválido ou repetido, campo em branco, "
                     "pergunta não respondida, respostas que não combinam.")
    with st.container(border=True):
        st.markdown("**A resolver**")
        _a_resolver(dados, f, com_docs)

    # ----------------------- controles -----------------------
    with st.container(horizontal=True, vertical_alignment="bottom", gap="small"):
        busca = st.text_input("Buscar entidade", placeholder="digite parte do nome", width=260,
                              icon=":material/search:")
        ver = st.segmented_control("Ver", ["Todas", "Aptas", "Pendentes", "Áreas Vale", "Com problema",
                                           "Eliminadas"],
                                   default="Todas",
                                   key="ranking_ver") or "Todas"
        todas_resp = st.toggle("Respostas e pontos", value=True, key="ranking_respostas",
                               help="Todas as respostas, na numeração do formulário, com os pontos ao lado "
                                    "de cada pergunta que vale nota.")
        with st.popover("Filtros", icon=":material/filter_list:"):
            situacoes = st.multiselect("Situação", SITUACOES, placeholder="Todas")
            regioes = st.multiselect("Região", sorted(r for r in f["Região"].unique() if r), placeholder="Todas")
            cidades = st.multiselect("Cidade", sorted(c for c in f["Cidade"].unique() if c), placeholder="Todas")
        with st.popover(f"Vagas: {vagas}", icon=":material/tune:"):
            novo = st.number_input("Quantas vagas", min_value=1, step=1, value=vagas, key="vagas_campo",
                                   help="Quantas organizações ficam como Classificada (as demais aptas ficam "
                                        "na fila). Fica salvo para toda a equipe.")
            if st.button("Salvar vagas", icon=":material/save:", disabled=int(novo) == vagas,
                         key="vagas_salvar"):
                from regras import vagas as _vagas
                st.session_state["vagas"] = _vagas.salvar(novo, quem=st.session_state.get("usuario", ""))
                st.toast(f"Vagas salvas: {int(novo)}.", icon=":material/check:")
                st.rerun()
        st.download_button("Planilha", exportacao.montar_planilha(f, vagas), "pontuacao_case2027.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           icon=":material/download:",
                           help="Todas as organizações, com as vagas em destaque e a coluna "
                                "'Interesse do patrocinador'.")

    # Ordem: aptas (pela posição), depois as pendentes nos documentos e, no fim, as eliminadas (pela nota)
    f["_ord"] = [(2 if el else (1 if pe else 0), p if p not in (None, "") and str(p) != "nan" else 10 ** 6, -n)
                 for el, pe, p, n in zip(eliminada, pendente, f["Posição"], f["Nota"])]
    vista = f.sort_values("_ord")
    if busca:
        vista = vista[vista["Entidade"].str.contains(busca, case=False, na=False, regex=False)]
    if situacoes:
        vista = vista[vista["Situação"].isin(situacoes)]
    if regioes:
        vista = vista[vista["Região"].isin(regioes)]
    if cidades:
        vista = vista[vista["Cidade"].isin(cidades)]
    if ver == "Aptas":
        vista = vista[vista["Posição"].notna()]
    elif ver == "Pendentes":
        vista = vista[vista["Situação"].isin(PENDENTES)]
    elif ver == "Áreas Vale":
        vista = vista[vista["Área Vale"].fillna(False).astype(bool)]
    elif ver == "Com problema":
        vista = vista[(vista["Problemas"] != "") & (vista["Status"] != "Eliminada")]
    elif ver == "Eliminadas":
        vista = vista[vista["Status"] == "Eliminada"]

    n_vale = int(f["Área Vale"].fillna(False).astype(bool).sum()) if "Área Vale" in f.columns else 0
    st.caption(f"{len(vista)} de {total} inscrições · {n_vale} em áreas da Vale (em laranja) · só a apta nos "
               "documentos tem posição · clique numa linha para a ficha; em duas ou mais, para comparar · role "
               "dentro da tabela (o título das colunas fica fixo) ou abra em tela cheia no canto dela.")

    disp = vista.copy()
    if com_docs:
        disp["Documentos"] = disp["Documentos"].map(lambda r: DOC_ROTULO.get(r, ""))
        receita_col = disp["Cartão Receita"] if "Cartão Receita" in disp.columns else [""] * len(disp)
        disp["Pendência"] = [" · ".join(x for x in [str(m or "") if s in PENDENTES else "", str(a or ""),
                                                  str(cr or "")] if x)
                             for s, m, a, cr in zip(disp["Situação"], disp["Docs motivo"], disp["Aviso"],
                                                    receita_col)]
    else:
        disp["Documentos"], disp["Pendência"] = "", ""
    resp_cols, pts_cols, nao_reconhecida = [], [], {}
    if todas_resp:
        por_dig = {so_digitos(r.get("cnpj", "")): r.to_dict() for _, r in dados.iterrows()}
        conf = _conferencia(dados, mapa)
        for chave, rotulo, bloco in RESPOSTAS:
            if bloco:  # pergunta que vale nota: os pontos vêm ANTES da resposta da mesma pergunta
                col = _col_pontos(chave)  # ("21 · pontos" | "21. Elaboração"), lendo da esquerda
                disp[col] = disp[bloco].astype(int)  # para a direita, sem parecer da pergunta seguinte
                resp_cols.append(col)
                pts_cols.append(col)
                i = int(bloco[1:]) - 1  # resposta que a régua não reconhece: marcar em vermelho
                nao_reconhecida[rotulo] = [str((conf.get(d) or [""] * 7)[i]).startswith("0 · não reconhecida")
                                           for d in disp["dig"]]
            disp[rotulo] = disp["dig"].map(lambda d, k=chave: str((por_dig.get(d) or {}).get(k, "") or "").strip())
            resp_cols.append(rotulo)
    disp["Vale"] = disp["Área Vale"].fillna(False).astype(bool).map(lambda x: "Vale" if x else "")
    # Inscreveu-se mais de uma vez (mesmo CNPJ): "2 envios (vale 05/12)" — o Ranking usa o último
    from regras import reenvios
    rep = reenvios.carregar()
    disp["Envios"] = disp["dig"].map(lambda d: f"{len(rep[d])} envios (vale {reenvios.data_br(rep[d][-1])})"
                                     if d in rep else "")
    colunas = ["Posição", "Entidade", "Vale", "Envios", "Nota", "Situação", "Documentos", "Pendência", "Problemas",
               "Cidade", "UF", "Anos"] + resp_cols
    disp = disp[colunas].rename(columns={"Anos": "Tempo (anos)"})
    # Eliminada não tem posição: mostra "—". Texto com espaços à esquerda para a ordem
    # continuar certa ao clicar no título (" 2" vem antes de "10"; "—" vai para o fim).
    disp["Posição"] = pd.to_numeric(disp["Posição"], errors="coerce").map(
        lambda v: "—" if pd.isna(v) else f"{int(v):>3}")

    def _cor_sit(val):
        return CORES_SITUACAO.get(val, "")

    def _cor_docs(val):
        return DOC_COR.get(val, "")

    vermelho = tema.COR_STATUS["vermelho"]

    def _cor_nao_reconhecida(col):
        marcas = nao_reconhecida.get(col.name, [False] * len(col))
        return [f"background-color:{vermelho[0]};color:{vermelho[1]}" if m else "" for m in marcas]

    def _cor_vale(val):  # áreas de atuação da Vale: laranja da marca
        return "background-color:#FFE8CC;color:#9A4A00;font-weight:700" if val == "Vale" else ""

    def _cor_envios(val):  # inscreveu-se de novo: azul claro
        return "background-color:#E3F0FF;color:#174A8C;font-weight:600" if val else ""

    estilo = disp.style.map(_cor_sit, subset=["Situação"]).map(_cor_docs, subset=["Documentos"]) \
        .map(_cor_vale, subset=["Vale"]).map(_cor_envios, subset=["Envios"]) \
        .format({"Tempo (anos)": "{:.1f}"}, na_rep="")
    if nao_reconhecida:
        estilo = estilo.apply(_cor_nao_reconhecida, subset=list(nao_reconhecida))
    col_cfg = {
        "Posição": st.column_config.TextColumn("Posição", width="small", pinned=True,
                                               help="Só as aptas nos documentos têm posição; pendentes e "
                                                    "eliminadas aparecem com —."),
        "Entidade": st.column_config.TextColumn("Entidade", width="large", pinned=True),
        "Nota": st.column_config.ProgressColumn("Nota", min_value=0, max_value=70, format="%d", width="small"),
        "Envios": st.column_config.TextColumn("Envios", width="medium",
                                              help="Inscreveu-se mais de uma vez com o mesmo CNPJ. Vale a última "
                                                   "inscrição (a data entre parênteses): é ela que está no Ranking."),
        "Vale": st.column_config.TextColumn("Vale", width="small", pinned=True,
                                            help="Organização numa cidade de atuação da Vale (só destaque; "
                                                 "não muda nota nem posição)."),
        "Documentos": st.column_config.TextColumn("Documentos", width="small",
                                                  help="Resultado da análise dos documentos. Só a Apta tem posição."),
        "Pendência": st.column_config.TextColumn("Pendência", width="large",
                                                 help="O que falta nos documentos e o aviso enviado "
                                                      "(e-mail/WhatsApp, aguardando resposta ou nova inscrição)."),
        "Problemas": st.column_config.TextColumn("Problemas", width="large",
                                                 help="Eliminatórias, CNPJ, campos em branco e avisos — tudo junto."),
    }
    for rot in resp_cols:
        if rot in pts_cols:
            col_cfg[rot] = st.column_config.ProgressColumn(rot, min_value=0, max_value=10, format="%d",
                                                           width="small",
                                                           help="Pontos que esta resposta deu (de 0 a 10).")
        else:
            col_cfg[rot] = st.column_config.TextColumn(rot, width="medium")
    # cabe na tela de um notebook: a rolagem fica dentro da tabela e o título das colunas não some
    altura = min(36 * (len(disp) + 1) + 4, 500)
    sel = st.dataframe(estilo, width="stretch", hide_index=True, height=altura, column_config=col_cfg,
                       on_select="rerun", selection_mode="multi-row", key="ranking_tabela")
    if todas_resp:
        st.caption("Perguntas na numeração do formulário · “21 · pontos” é a nota da resposta 21 (0 a 10) · "
                   "em vermelho: resposta que a régua não reconhece (confira no Wix).")

    # ----------------------- ficha (1 linha) ou comparação (2+) -----------------------
    linhas = sel.selection.rows if sel else []
    if len(linhas) == 1:
        entidade = disp.iloc[linhas[0]]["Entidade"]
        with st.container(border=True):
            st.subheader(entidade)
            _ui.ficha(f, entidade, dados, mapa)
    elif len(linhas) >= 2:
        _comparar(vista.iloc[linhas], dados, mapa)

    # ----------------------- segunda tabela: sugestões de mudanças -----------------------
    _sugestoes(dados, f)


def _comparar(sel, dados, mapa):
    """Lado a lado: nota, situação, problemas e cada resposta com os pontos que deu."""
    por_dig = {so_digitos(r.get("cnpj", "")): r.to_dict() for _, r in dados.iterrows()}
    nomes = [str(n) for n in sel["Entidade"]]
    nomes = [n if nomes.count(n) == 1 else f"{n} ({i + 1})" for i, n in enumerate(nomes)]
    linhas = {"Nota": [int(x) for x in sel["Nota"]], "Situação": list(sel["Situação"]),
              "Problemas": [p or "—" for p in sel["Problemas"]]}
    for chave, rotulo, bloco in RESPOSTAS:
        valores = []
        for d, (_, linha) in zip(sel["dig"], sel.iterrows()):
            resp = str((por_dig.get(d) or {}).get(chave, "") or "").strip() or "—"
            valores.append(f"{int(linha[bloco])} pts · {resp}" if bloco else resp)
        linhas[rotulo] = valores
    tabela = pd.DataFrame(linhas, index=nomes).T
    with st.container(border=True):
        st.subheader(f"Comparando {len(nomes)} entidades")
        st.caption("Nota, situação, problemas e cada pergunta na numeração do formulário. Nas que valem nota, "
                   "os pontos aparecem antes da resposta.")
        st.dataframe(tabela, width="stretch", height=min(36 * (len(tabela) + 1) + 4, 900),
                     column_config={"_index": st.column_config.TextColumn("Pergunta", width="medium",
                                                                          pinned=True)})
