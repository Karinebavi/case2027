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
           "Sem esporte": "background-color:#F6E4E4;color:#8A2A2A;font-weight:600",
           "—": "color:#9A9A9A",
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
        st.info("Não há sugestões para revisar.")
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
        qtd = sum(bool(docs.get(d, {}).get("cartao_data")) for d in nomes)
        if qtd:
            st.info(f"{qtd} com data do cartão pendente. Abra **Consulta CNPJ** antes de enviar avisos.")
        _conferir_documentos(dados, f, docs, nomes, ordem)
        _avisar_documentos(dados, docs, nomes, ordem)
    _respostas_que_nao_combinam(dados, f, ordem)
    _passo_sugestoes(dados, f, ordem)
    if next(ordem) == 1:
        st.caption("Nada a resolver agora.")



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
    """Só falta a equipe olhar o documento: ver onde olhar, abrir e aprovar aqui (telas/_conferir.py)."""
    from telas import _conferir
    if _conferir.da_equipe(docs, nomes):
        _conferir.caixa(docs, nomes, lambda d: _baixar_documentos(dados, f, d),
                        titulo=f"{next(ordem)}. Conferir os documentos (equipe)", chave="rk")


def _avisar_documentos(dados, docs, nomes, ordem):
    """Aviso por e-mail/WhatsApp com o que falta nos documentos (e o prazo da nova inscrição)."""
    from regras import avisos, contato
    from telas import _aviso
    com_pontos = [d for d in nomes if (docs.get(d) or {}).get("pontos")]
    if not com_pontos:
        return
    feitos = avisos.carregar("documentos")
    avisadas = [d for d in com_pontos if (feitos.get(d) or {}).get("avisada_em")]
    fila = [d for d in com_pontos if d not in avisadas]
    titulo = f"{next(ordem)}. Pendências documentais · {len(fila)} a avisar · {len(avisadas)} já avisadas"
    with st.expander(titulo, icon=":material/forward_to_inbox:"):
        historico = avisadas and st.toggle("Consultar já avisadas", key="rk_docs_historico")
        if not historico and not fila:
            st.success("Todas as organizações desta lista já foram avisadas.")
            return
        opcoes = avisadas if historico else fila
        chave = "rk_docs_avisadas" if historico else "rk_docs_fila"
        if st.session_state.get(chave) not in opcoes:
            st.session_state.pop(chave, None)
        dig = st.selectbox("Organização", opcoes, format_func=nomes.get, key=chave)
        if historico:
            registro = feitos[dig]
            status = _aviso.ESPERAS.get(registro.get("espera"), "Aviso registrado")
            st.caption(f"{status} · Avisada em {registro['avisada_em']}")
        else:
            st.caption(f"Prazo para nova inscrição em {contato.PRAZO_REINSCRICAO}. "
                       "Depois do envio, clique em “Marcar como avisada” para retirar da fila.")
        info = docs.get(dig) or {}
        pontos = info.get("pontos") or []
        for ponto in pontos:
            st.markdown(f"- {ponto}")
        if historico and not st.checkbox("Preparar novo contato", key=f"rk_reabrir_{dig}"):
            return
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
        def abrir_sugestoes():
            st.session_state["area_Ranking"] = "Sugestões"
        st.button("Revisar sugestões", on_click=abrir_sugestoes)


def consulta_cnpj(dados, f):
    """Separa a data do cartão das demais pendências sem mudar a decisão da equipe."""
    from regras import receita
    if st.session_state.get("_consulta_msg"):
        st.info(st.session_state.pop("_consulta_msg"))
    docs = _calculo._docs(dados)
    pend = f[f["Situação"] == "Pendente (documentos)"]
    nomes = dict(zip(pend["dig"], pend["Entidade"]))
    cartao = [d for d in nomes if docs.get(d, {}).get("cartao_data")]
    outras = {}
    for d in cartao:
        itens = docs[d].get("pontos", []) + docs[d].get("confira", [])
        outras[d] = ", ".join(i.split(":")[0] for i in itens if not i.startswith("Data de emissão:"))
    if not cartao:
        st.success("Nenhuma inscrição pendente por data de emissão do cartão CNPJ.")
        return
    so_data = sum(not outras[d] for d in cartao)
    st.markdown(f"**{len(cartao)} para consultar** · Só a data do cartão ({so_data}) · "
                f"Com outras pendências ({len(cartao) - so_data})")
    st.dataframe(pd.DataFrame([{"Organização": nomes[d], "Falta além da data": outras[d] or "Nada"}
                               for d in sorted(cartao, key=lambda x: bool(outras[x]))]),
                 hide_index=True, width="stretch")
    st.caption("A consulta salva os resultados e recalcula o Ranking. Uma confirmação válida resolve "
               "apenas a data do cartão e pode mudar quem ocupa as vagas.")
    if st.button("Consultar e atualizar Ranking", icon=":material/travel_explore:", key="consultar_receita"):
        with st.spinner(f"Consultando {len(cartao)} CNPJ na Receita..."):
            r = receita.consultar(cartao, quem=st.session_state.get("usuario", ""))
        _calculo._externos.clear()
        sem = [nomes[d] for d, v in r.items() if not v]
        st.session_state["_consulta_msg"] = (f"Consulta na Receita feita: {len(r) - len(sem)} de {len(r)}."
                                       + (f" Sem resposta: {', '.join(sem)}." if sem else ""))
        st.rerun()


def mostrar():
    _ui.cabecalho(2)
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
    secao = _ui.secao("Ranking", ["Classificação", "A resolver", "Consulta CNPJ", "Sugestões"])
    if secao == "Consulta CNPJ":
        consulta_cnpj(dados, f)
        return
    if secao == "A resolver":
        _a_resolver(dados, f, com_docs)
        return
    if secao == "Sugestões":
        _sugestoes(dados, f)
        return
    _ui.resumo(("Inscrições", total), ("Classificadas", int(f["Situação"].eq("Classificada").sum())),
               ("Na espera", int(f["Situação"].eq("Fila de espera").sum())),
               ("Pendentes", int(pendente.sum())), ("Eliminadas", int(eliminada.sum())))
    ss = st.session_state
    salvo = ss.get("_ranking_filtros", {})
    opcoes = ["Todas", "Classificadas", "Fila de espera", "Pendentes", "Eliminadas", "Aptas", "Áreas Vale", "Com problema"]
    a, b, c, d = st.columns([2.5, 1.7, 1, 1], gap="small", vertical_alignment="bottom")
    busca = a.text_input("Buscar organização", value=salvo.get("busca", ""), placeholder="Nome ou CNPJ",
                         icon=":material/search:", key="rk_busca", label_visibility="collapsed")
    ver = b.selectbox("Exibir", opcoes, index=opcoes.index(salvo.get("ver", "Todas")),
                      key="ranking_ver", label_visibility="collapsed")
    with c.popover("Filtros", width="stretch"):
        def escolher(rotulo, itens):
            return st.multiselect(rotulo, itens, default=[v for v in salvo.get(rotulo, []) if v in itens],
                                  placeholder="Todas", key="rk_" + rotulo)
        situacoes = escolher("Situação", list(SITUACOES))
        regioes = escolher("Região", sorted(r for r in f["Região"].unique() if r))
        cidades = escolher("Cidade", sorted(x for x in f["Cidade"].unique() if x))
        todas_resp = st.toggle("Respostas e pontos", value=salvo.get("respostas", False), key="ranking_respostas")
        def limpar():
            ss.pop("_ranking_filtros", None)
            for k in ("rk_busca", "ranking_ver", "rk_Situação", "rk_Região", "rk_Cidade", "ranking_respostas"):
                ss.pop(k, None)
        st.button("Limpar filtros", on_click=limpar, key="limpar_ranking")
    ss["_ranking_filtros"] = {"busca": busca, "ver": ver, "Situação": situacoes, "Região": regioes,
                              "Cidade": cidades, "respostas": todas_resp}
    with d.popover("Mais", width="stretch"):
        st.download_button("Baixar todas em Excel", lambda: exportacao.montar_planilha(f, vagas),
                           "pontuacao_case2027.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           icon=":material/download:", on_click="ignore")
        st.divider()
        novo = st.number_input("Vagas da seleção", min_value=1, step=1, value=vagas, key="vagas_campo",
                               help="Define o limite entre classificação e fila de espera para toda a equipe.")
        if st.button("Salvar vagas", disabled=int(novo) == vagas, key="vagas_salvar"):
            from regras import vagas as _vagas
            ss["vagas"] = _vagas.salvar(novo, quem=ss.get("usuario", ""))
            st.rerun()

    # Ordem: aptas (pela posição), depois as pendentes nos documentos e, no fim, as eliminadas (pela nota)
    f["_ord"] = [(2 if el else (1 if pe else 0), p if p not in (None, "") and str(p) != "nan" else 10 ** 6, -n)
                 for el, pe, p, n in zip(eliminada, pendente, f["Posição"], f["Nota"])]
    vista = f.sort_values("_ord")
    if busca:
        por_nome = vista["Entidade"].str.contains(busca.strip(), case=False, na=False, regex=False)
        digitos = so_digitos(busca)
        vista = vista[por_nome | (vista["dig"].str.contains(digitos, regex=False) if digitos else False)]
    if ver in ("Classificadas", "Fila de espera"):
        vista = vista[vista["Situação"].eq("Classificada" if ver == "Classificadas" else ver)]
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

    ativos = situacoes + regioes + cidades
    if ativos:
        st.caption("Filtros aplicados · " + " · ".join(ativos))
    if not len(vista):
        st.info("Nenhuma organização encontrada. Ajuste a busca ou limpe os filtros.")
        st.button("Mostrar todas", on_click=limpar)
        return
    st.caption(f"{len(vista)} de {total} · Selecione uma linha para a ficha ou várias para comparar.")
    acao = st.container()
    disp = vista.copy()
    if com_docs:
        # Eliminada (pelas perguntas, CNPJ novo ou edição anterior): os documentos não contam e não se pede
        # nada a ela (pedido da Karine, 18/12/2026) — mostra "—", sem "Não apta"/"Apta"/"Não lida" que confundem.
        # Só quando o próprio estatuto é o motivo (sem esporte) a coluna diz isso.
        elim = disp["Situação"] == "Eliminada"
        disp["Documentos"] = [("Sem esporte" if r == "ELIMINADA" else "—") if e else DOC_ROTULO.get(r, "")
                              for r, e in zip(disp["Documentos"], elim)]
        receita_col = disp["Cartão Receita"] if "Cartão Receita" in disp.columns else [""] * len(disp)
        disp["Pendência"] = ["" if e else " · ".join(x for x in [str(m or "") if s in PENDENTES else "",
                                                                 str(a or ""), str(cr or "")] if x)
                             for e, s, m, a, cr in zip(elim, disp["Situação"], disp["Docs motivo"], disp["Aviso"],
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
    colunas = ["Posição", "Entidade", "Nota", "Situação", "Documentos", "Pendência", "Problemas", "Vale", "Envios",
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
        "Posição": st.column_config.TextColumn("Pos.", width=55, pinned=True,
                                               help="Só as aptas nos documentos têm posição; pendentes e "
                                                    "eliminadas aparecem com —."),
        "Entidade": st.column_config.TextColumn("Organização", width=240),
        "Nota": st.column_config.ProgressColumn("Nota", min_value=0, max_value=70, format="%d", width="small"),
        "Envios": st.column_config.TextColumn("Envios", width="medium",
                                              help="Inscreveu-se mais de uma vez com o mesmo CNPJ. Vale a última "
                                                   "inscrição (a data entre parênteses): é ela que está no Ranking."),
        "Vale": st.column_config.TextColumn("Vale", width="small",
                                            help="Organização numa cidade de atuação da Vale (só destaque; "
                                                 "não muda nota nem posição)."),
        "Documentos": st.column_config.TextColumn("Documentos", width="small",
                                                  help="Resultado da análise dos documentos. Só a Apta tem posição. Eliminada aparece com \"—\" (os documentos não contam); \"Sem esporte\" quando o estatuto é o motivo da eliminação."),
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
    altura = min(36 * (len(disp) + 1) + 4, 425)
    ordem_colunas = ["Posição", "Entidade", "Nota", "Situação"]
    if ver in ("Pendentes", "Com problema", "Eliminadas"):
        ordem_colunas += ["Problemas" if ver != "Pendentes" else "Pendência"]
    if todas_resp:
        ordem_colunas += resp_cols
    ordem_colunas += [c for c in disp.columns if c not in ordem_colunas]
    col_cfg["Situação"] = st.column_config.TextColumn("Situação", width=178)
    col_cfg["Documentos"] = st.column_config.TextColumn("Documentos", width=143)
    from hashlib import sha256
    assinatura = sha256(str((list(vista["dig"]), list(vista.index), todas_resp)).encode()).hexdigest()[:12]
    sel = st.dataframe(estilo, column_order=ordem_colunas, width="stretch", hide_index=True, height=altura, column_config=col_cfg,
                       on_select="rerun", selection_mode="multi-row", key="ranking_tabela_" + assinatura)
    if todas_resp:
        st.caption("Perguntas na numeração do formulário · “21 · pontos” é a nota da resposta 21 (0 a 10) · "
                   "em vermelho: resposta que a régua não reconhece (confira no Wix).")

    # ----------------------- ficha (1 linha) ou comparação (2+) -----------------------
    linhas = sel.selection.rows if sel else []
    if len(linhas) == 1:
        escolhida = vista.iloc[linhas[0]]
        with acao:
            with st.container(horizontal=True, vertical_alignment="center"):
                if 3 in _ui.PAGINAS and escolhida["Status"] != "Eliminada" and escolhida["dig"]:
                    if st.button("Prontuário", icon=":material/folder_open:", type="primary"):
                        ss["_abrir_cnpj"] = escolhida["dig"]
                        ss["_origem_ranking"] = True
                        st.switch_page(_ui.PAGINAS[3])
                if st.button("Ver pontuação", icon=":material/analytics:"):
                    _abrir_ficha(f, escolhida, dados, mapa)
                st.caption(str(escolhida["Entidade"]))
            motivo = disp.iloc[linhas[0]]["Pendência"] or escolhida["Problemas"]
            if motivo:
                st.info(str(motivo))
    elif len(linhas) >= 2:
        with acao:
            if st.button(f"Comparar {len(linhas)} organizações", type="primary"):
                _abrir_comparacao(vista.iloc[linhas], dados, mapa)


@st.dialog("Pontuação da organização", width="large")
def _abrir_ficha(f, escolhida, dados, mapa):
    st.subheader(str(escolhida["Entidade"]))
    _ui.ficha(f, escolhida["Entidade"], dados, mapa, selecionada=escolhida)


@st.dialog("Comparação", width="large")
def _abrir_comparacao(vista, dados, mapa):
    _comparar(vista, dados, mapa)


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
