# -*- coding: utf-8 -*-
"""
Tela 1 — Importar (base acumulada)
==================================
Sobe o CSV das inscrições exportado do Wix. O sistema reconhece as colunas,
normaliza e SOMA à base — que fica guardada e cresce a cada arquivo, sem
duplicar entidades (o CNPJ é a chave). Você pode baixar a base e zerá-la.
"""
import re

import streamlit as st

import pandas as pd

from regras import leitura, mapeamento, normalizacao, base_dados, nuvem, wix
from base import campos as campos_def
from telas import _ui


def _carregar_base_para_sessao():
    """Garante que a base acumulada esteja carregada na sessão."""
    base = base_dados.para_telas(base_dados.carregar())
    st.session_state["dados"] = base
    st.session_state["mapa"] = normalizacao.mapa_identidade()
    st.session_state["mapa_ok"] = len(base) > 0
    return base


def mostrar():
    if "dados" not in st.session_state:
        _carregar_base_para_sessao()

    _ui.cabecalho(1)
    area = _ui.secao("Inscrições", ["Organizações", "Conferir CNPJ", "Listas", "Importação", "Histórico"])
    if area == "Organizações":
        _painel_base(st.session_state["dados"])
    elif area == "Conferir CNPJ":
        painel_cnpj()
    elif area == "Listas":
        painel_reenvios()
        painel_ja_participaram()
        painel_areas_vale()
    elif area == "Importação":
        atualizacao_automatica()
        origem = st.radio("Outra origem", ["Arquivo CSV", "Outro formulário Wix"], horizontal=True)
        if origem == "Arquivo CSV":
            arquivo = st.file_uploader("Arquivo CSV das inscrições", type=["csv"], key="upload_csv")
            if arquivo is not None:
                _processar_upload(arquivo)
        else:
            _sincronizar_wix()
    else:
        _historico()


def _historico():
    """Trilha de auditoria: quem fez o quê e quando (só com a nuvem ativa)."""
    if not nuvem.ativo():
        return
    with st.container():
        try:
            linhas = nuvem.historico(300)
        except Exception as erro:
            st.warning(f"Não consegui ler o histórico agora ({type(erro).__name__}).")
            return
        if not linhas:
            st.caption("Nenhuma alteração registrada ainda.")
            return
        df = pd.DataFrame(linhas)
        df["quando"] = (pd.to_datetime(df["quando"], utc=True)
                        .dt.tz_convert("America/Sao_Paulo").dt.strftime("%d/%m/%Y %H:%M"))
        df["detalhe"] = df["detalhe"].astype(str)
        st.dataframe(df.rename(columns={"quando": "Quando", "quem": "Quem",
                                        "acao": "Ação", "detalhe": "Detalhe"}),
                     width="stretch", hide_index=True, height=300)


def _processar_upload(arquivo):
    try:
        novo = leitura.ler_csv(arquivo)
    except leitura.ArquivoCorrompido as aviso:
        st.error(str(aviso))
        return
    except Exception as erro:
        # LGPD: o erro de leitura pode citar o conteúdo da linha (nome, CNPJ, e-mail).
        st.error(f"Não consegui ler esse arquivo ({type(erro).__name__}). Confira se é o CSV exportado do Wix.")
        return
    _processar_df(novo, origem=getattr(arquivo, "name", ""), sufixo="csv")


def _processar_df(novo, origem, sufixo):
    """Núcleo compartilhado: mapeia, confirma e soma à base. Serve tanto para o
    CSV quanto para a sincronização com o Wix (o `novo` já é um DataFrame)."""
    colunas = list(novo.columns)
    auto = mapeamento.auto_map(colunas)

    # Essenciais para a base: sem nome e CNPJ não dá para pontuar nem deduplicar.
    # As demais perguntas obrigatórias, se não vierem no formulário (ex.: uma
    # pergunta que só existe este ano), NÃO bloqueiam — elas pontuam 0.
    ESSENCIAIS = {"nome_entidade", "cnpj"}
    obrig = [(ch, rot) for (_g, ch, rot, ob, _d) in campos_def.CAMPOS if ob]
    faltando = [(ch, rot) for ch, rot in obrig if not auto.get(ch)]
    manual = {}
    if faltando:
        st.caption("Perguntas que o sistema não reconheceu neste formulário. Se existirem com "
                   "outro nome, aponte a coluna; as que não existirem pontuam 0.")
        opcoes = ["— não encontrada —"] + colunas
        for ch, rot in faltando:
            escolha = st.selectbox(rot, opcoes, key=f"map_{ch}_{sufixo}")
            if escolha and not escolha.startswith("—"):
                manual[ch] = escolha

    mapa = dict(auto)
    mapa.update(manual)
    falta_ess = [rot for ch, rot in obrig if ch in ESSENCIAIS and not mapa.get(ch)]
    falta_pont = [rot for ch, rot in obrig if ch not in ESSENCIAIS and not mapa.get(ch)]

    if falta_ess:
        st.warning(f"**{len(novo)}** inscrições. Faltam campos essenciais ({', '.join(falta_ess)}) — "
                   "aponte a coluna certa acima para continuar.")
    elif falta_pont:
        st.info(f"**{len(novo)}** inscrições. As perguntas não encontradas "
                f"({', '.join(falta_pont)}) vão pontuar 0 — o resto é somado normalmente.")
    else:
        st.write(f"**{len(novo)}** inscrições. Tudo reconhecido.")

    if st.button("Somar à base", type="primary", disabled=bool(falta_ess), key=f"somar_{sufixo}"):
        novos_norm = normalizacao.normalizar(novo, mapa)
        base = base_dados.carregar()
        final, cnpjs_novos, n_atualizados = base_dados.acumular(base, novos_norm)
        base_dados.salvar(final)
        nuvem.registrar("importar", {
            "origem": origem, "linhas_no_arquivo": len(novo),
            "novas": len(cnpjs_novos), "atualizadas": n_atualizados, "total_base": len(final)})
        st.session_state["dados"] = base_dados.para_telas(final)
        st.session_state["mapa"] = normalizacao.mapa_identidade()
        st.session_state["mapa_ok"] = len(final) > 0
        st.session_state["novos_cnpjs"] = cnpjs_novos
        # limpa caches de cálculo para refletir a base nova
        st.cache_data.clear()
        st.success(
            f"{len(cnpjs_novos)} novas · {n_atualizados} atualizadas · "
            f"base agora com {len(final)} inscrições."
        )
        st.rerun()


@st.cache_data(ttl=600, show_spinner=False)
def _wix_formularios():
    """Lista (id, nome) dos formulários: primeiro o configurado no Secrets, depois
    os de inscrição do ano mais recente (o 1º da lista é o que vem escolhido)."""
    forms = wix.listar_formularios()
    configurado = wix._cfg().get("form_id")

    def ordem(f):
        fid, nome = f[0], (f[1] or "")
        anos = [int(a) for a in re.findall(r"\b20\d{2}\b", nome)]
        return (fid != configurado, "inscri" not in nome.lower(), -max(anos, default=0), nome)
    return sorted(forms, key=ordem)


def _quando(iso):
    try:
        d = pd.to_datetime(iso, utc=True).tz_convert("America/Sao_Paulo")
        return d.strftime("%d/%m às %H:%M")
    except Exception:
        return "—"


def atualizar_se_antigo(minutos=60):
    """Rede de segurança do robô: na 1ª vez que a equipe abre o sistema (por sessão),
    se a última busca no Wix tem mais de `minutos`, busca agora. Nunca trava o sistema."""
    import datetime as dt
    import os

    from regras import atualizacao
    if st.session_state.get("_wix_conferido") or os.environ.get("CASE_TESTE"):
        return
    st.session_state["_wix_conferido"] = True
    try:
        if not (wix.ativo() and nuvem.ativo()):
            return
        ult = atualizacao.ultima() or {}
        quando = dt.datetime.fromisoformat(ult["quando"]) if ult.get("quando") else None
        if quando and dt.datetime.now(dt.timezone.utc) - quando < dt.timedelta(minutes=minutos):
            return
        with st.spinner("Buscando inscrições novas no Wix…"):
            r = atualizacao.atualizar(origem=nuvem.quem())
        if r.get("ok") and r.get("novas"):
            st.session_state["novos_cnpjs"] = set(r.get("cnpjs_novos") or [])
            st.toast(f"{r['novas']} inscrição(ões) nova(s) do Wix.")
    except Exception:  # a busca nunca impede o sistema de abrir
        pass


def atualizacao_automatica():
    """Painel 'Inscrições do Wix': última atualização do robô + botão Atualizar agora."""
    from regras import atualizacao
    if not wix.ativo():
        st.warning("A ligação com o Wix está desligada no sistema online: falta a seção [wix] nos "
                   "Secrets. Sem ela, as inscrições não chegam sozinhas.", icon=":material/sync_disabled:")
        return
    ult = atualizacao.ultima()
    with st.container(border=True):
        c = st.columns([3, 1], vertical_alignment="center")
        if ult and ult.get("ok"):
            from regras import reenvios
            rep = reenvios.carregar()
            extra = sum(len(v) - 1 for v in rep.values())
            envios = ult.get("no_wix")
            explica = (f" = {envios - extra} organizações ({len(rep)} se inscreveram mais de uma vez; "
                       "vale a última)") if rep and isinstance(envios, int) else ""
            c[0].markdown(f"**Inscrições do Wix** · atualizadas em {_quando(ult.get('quando'))} "
                          f"({ult.get('origem', 'robô')}): {ult.get('novas', 0)} nova(s), "
                          f"{envios if envios is not None else '—'} envios no formulário{explica}.")
            c[0].caption("O robô confere o Wix de 2 em 2 horas, e o sistema confere ao ser aberto se a "
                         "última busca tem mais de 1 hora. Use o botão para não esperar.")
        elif ult:
            c[0].error(f"A última atualização ({_quando(ult.get('quando'))}) falhou: {ult.get('erro')}.")
        else:
            c[0].markdown("**Inscrições do Wix** · o robô ainda não rodou. Use o botão para buscar agora.")
        if c[1].button("Atualizar agora", type="primary", icon=":material/sync:", width="stretch",
                       key="atualizar_agora"):
            with st.spinner("Buscando inscrições novas no Wix…"):
                r = atualizacao.atualizar(origem=nuvem.quem())
            if r.get("ok"):
                if r.get("novas") or r.get("atualizadas"):
                    st.session_state["dados"] = base_dados.para_telas(base_dados.carregar())
                    st.session_state["mapa"] = normalizacao.mapa_identidade()
                    st.session_state["mapa_ok"] = len(st.session_state["dados"]) > 0
                    st.session_state["novos_cnpjs"] = set(r.get("cnpjs_novos") or [])
                    st.cache_data.clear()
                st.toast(f"{r.get('novas', 0)} inscrição(ões) nova(s).")
            else:
                st.toast(f"Não consegui atualizar: {r.get('erro')}")
            st.rerun()


def painel_reenvios():
    """Quem se inscreveu mais de uma vez: a lista, com as datas e qual envio vale."""
    from regras import reenvios
    from regras.memoria import so_digitos
    rep = reenvios.carregar()
    base = st.session_state.get("dados")
    if not rep or base is None or not len(base):
        return
    nomes = {so_digitos(r.get("cnpj", "")): str(r.get("nome_entidade") or "—").strip() for _, r in base.iterrows()}
    with st.expander(f"Inscreveram-se mais de uma vez · {len(rep)} organizações (vale a última)",
                     icon=":material/repeat:"):
        st.caption("Mesmo CNPJ, mais de um envio no Wix. O sistema fica com a inscrição mais recente — é ela "
                   "que vale no Ranking (coluna Envios). As anteriores continuam guardadas no Wix.")
        st.dataframe(pd.DataFrame({
            "Organização": [nomes.get(d, "—") for d in rep],
            "Envios": [len(v) for v in rep.values()],
            "Datas dos envios": [", ".join(reenvios.data_br(x) for x in v) for v in rep.values()],
            "Vale a de": [reenvios.data_br(v[-1]) for v in rep.values()],
        }), hide_index=True, width="stretch")


def painel_ja_participaram():
    """Quem já participou do CASE em outros anos: eliminado na Etapa 1. A lista fica no banco."""
    from regras import anteriores, cnpj
    if not nuvem.ativo():
        return
    lista = anteriores.carregar()
    with st.expander(f"Já participaram do CASE · {len(lista)} organizações (são eliminadas)",
                     icon=":material/history:"):
        st.caption("Quem está nesta lista não é classificado: vira Eliminada no Ranking, com o motivo. "
                   "Reconhece pelo CNPJ igual ou pelo nome praticamente igual.")
        if lista:
            st.dataframe(pd.DataFrame({"Organização": [x.get("nome") for x in lista],
                                       "CNPJ": [cnpj.formatar(x.get("cnpj")) or x.get("cnpj") or "—" for x in lista],
                                       "De onde": [", ".join(x.get("fontes") or []) for x in lista]}),
                         hide_index=True, width="stretch", height=260)
        colado = st.text_area("Acrescentar (uma por linha: Nome e CNPJ, como na planilha)", key="anteriores_colar",
                              placeholder="ASSOCIAÇÃO EXEMPLO	00.000.000/0000-00", height=120)
        c = st.columns([2, 1], vertical_alignment="bottom")
        fonte = c[0].text_input("De qual edição?", "edições anteriores", key="anteriores_fonte")
        if c[1].button("Acrescentar à lista", icon=":material/playlist_add:", width="stretch",
                       disabled=not colado.strip()):
            novos = anteriores.ler_colado(colado, fonte.strip() or "edições anteriores")
            antes = len(lista)
            lista = anteriores.juntar(lista, novos)
            anteriores.salvar(lista, nuvem.quem(), {"acrescentadas": len(lista) - antes})
            st.cache_data.clear()
            st.toast(f"{len(lista) - antes} organização(ões) nova(s) na lista; {len(novos)} lida(s).")
            st.rerun()


def painel_areas_vale():
    """Cidades de atuação da Vale: as organizações delas ganham destaque no Ranking e na planilha."""
    from regras import areas
    if not nuvem.ativo():
        return
    lista = areas.carregar()
    with st.expander(f"Áreas da Vale · {len(lista)} cidades (destaque no Ranking e na planilha)",
                     icon=":material/location_city:"):
        st.caption("Só destaque: não muda nota nem posição. No Ranking, a coluna Vale fica em laranja e o "
                   "botão “Áreas Vale” mostra só elas.")
        if lista:
            ufs = sorted({x["uf"] for x in lista})
            for uf in ufs:
                cidades = sorted(x["cidade"] for x in lista if x["uf"] == uf)
                st.markdown(f"**{uf}** ({len(cidades)}): " + ", ".join(cidades))
        colado = st.text_area("Acrescentar cidades (uma por linha, como “Cidade/UF”, ou a UF numa linha e as "
                              "cidades embaixo)", key="vale_colar", height=110)
        if st.button("Acrescentar à lista", icon=":material/playlist_add:", key="vale_add",
                     disabled=not colado.strip()):
            novos, nao = areas.ler_colado(colado)
            antes = len(lista)
            lista = areas.juntar(lista, novos)
            areas.salvar(lista, {"acrescentadas": len(lista) - antes})
            st.cache_data.clear()
            st.toast(f"{len(lista) - antes} cidade(s) nova(s) na lista.")
            if nao:
                st.session_state["_vale_nao"] = nao
            st.rerun()
        if st.session_state.get("_vale_nao"):
            st.warning("Não reconheci: " + ", ".join(st.session_state.pop("_vale_nao"))
                       + ". Confira o nome e a UF.")


def painel_cnpj():
    """CNPJs a conferir: o sistema sugere a correção (com a prova) e a equipe confirma."""
    from regras import cnpj
    from regras.memoria import so_digitos
    from telas import _calculo
    base = st.session_state.get("dados")
    if base is None or len(base) == 0 or not nuvem.ativo():
        return
    diags = st.session_state.get("_cnpj_diags")
    if diags is None:
        diags = cnpj.carregar_diagnosticos()
        st.session_state["_cnpj_diags"] = diags
    itens, sem_diag = [], 0
    for _, linha in base.iterrows():
        k = cnpj._chave(linha)
        d = diags.get(k)
        if d is None:
            sem_diag += 1
        elif d.get("status") in cnpj.A_CONFERIR and d.get("digitado") == so_digitos(linha.get("cnpj")):
            itens.append((k, linha, d))

    with st.container(border=True, key="painel_cnpj"):
        c = st.columns([3, 1], vertical_alignment="center")
        if itens:
            c[0].markdown(f"**CNPJs a conferir** · {len(itens)} inscrição(ões)")
        else:
            c[0].markdown("**CNPJs a conferir** · nenhum" + (f" ({sem_diag} ainda não conferida(s))" if sem_diag else ""))
        c[0].caption("O sistema confere o dígito do CNPJ, o nome na Receita e o campo de confirmação, e sugere a "
                     "correção. Nada muda sem você clicar; o número original fica no histórico.")
        if c[1].button("Conferir agora", icon=":material/fact_check:", width="stretch", key="cnpj_conferir"):
            with st.spinner("Conferindo os CNPJs na Receita…"):
                diags = cnpj.conferir_base(base, estado=_calculo.estado(), so_novas=False, diags=diags)
                cnpj.salvar_diagnosticos(diags)
            st.session_state["_cnpj_diags"] = diags
            st.rerun()
        for k, linha, d in itens:
            nome = str(linha.get("nome_entidade") or "—")
            from telas import _aviso
            titulo = f"{nome} · {cnpj.ROTULO.get(d['status'], d['status'])}" + _aviso.titulo_espera(d)
            with st.expander(titulo, expanded=len(itens) <= 3):
                st.markdown(f"Digitado: **{cnpj.formatar(d.get('digitado')) or '—'}** · {d.get('detalhe', '')}")
                opcoes = {}
                for s in d.get("sugestoes") or []:
                    bate = f" · nome bate {int(s['semelhanca'] * 100)}%" if s.get("semelhanca") is not None else ""
                    rotulo = (f"{cnpj.formatar(s['cnpj'])} — {s.get('razao_social') or 'nome não consultado'}"
                              + (f" ({s['municipio']})" if s.get("municipio") else "") + f" · {s['fonte']}{bate}")
                    opcoes[rotulo] = s["cnpj"]
                outro_rot = "Digitar o CNPJ certo"
                if opcoes:
                    escolha = st.radio("Sugestões (a primeira é a mais provável)", list(opcoes) + [outro_rot],
                                       key=f"cnpj_sug_{k}")
                else:
                    st.caption("Nenhuma sugestão segura. Confira no cartão CNPJ ou no site da Receita.")
                    escolha = outro_rot
                novo = opcoes.get(escolha)
                if escolha == outro_rot:
                    novo = st.text_input("CNPJ certo", key=f"cnpj_outro_{k}", placeholder="00.000.000/0000-00")
                b = st.columns(2)
                if b[0].button("Corrigir", type="primary", icon=":material/check:", key=f"cnpj_corrigir_{k}",
                               width="stretch"):
                    if not cnpj.valido(novo):
                        st.warning("Esse CNPJ não existe (dígito verificador errado). Confira o número.")
                    else:
                        try:
                            if not cnpj.corrigir(k, novo, nuvem.quem()):
                                st.warning("Inscrição não localizada. Atualize a base.")
                                return
                        except ValueError as erro:
                            st.error(str(erro))
                            return
                        st.session_state["dados"] = base_dados.para_telas(base_dados.carregar())
                        for chave in ("_cnpj_diags", "processo"):
                            st.session_state.pop(chave, None)
                        st.cache_data.clear()
                        st.toast(f"CNPJ corrigido para {cnpj.formatar(novo)}.")
                        st.rerun()
                if b[1].button("Está certo, manter", icon=":material/do_not_disturb_on:", key=f"cnpj_manter_{k}",
                               width="stretch"):
                    cnpj.manter(k, nuvem.quem())
                    st.session_state.pop("_cnpj_diags", None)
                    st.rerun()
                _avisar_cnpj(k, linha, d, diags, base)


def _nova_inscricao_parecida(k, linha, base):
    """Outra inscrição (não esta) com nome parecido — a entidade pode ter se inscrito de novo."""
    from regras import cnpj
    nome = str(linha.get("nome_entidade") or "")
    achadas = []
    for _, outra in base.iterrows():
        if cnpj._chave(outra) == k:
            continue
        if cnpj.semelhanca(nome, outra.get("nome_entidade")) >= cnpj.LIMIAR_NOME:
            achadas.append(outra)
    return achadas


def _avisar_cnpj(k, linha, d, diags, base):
    """E-mail pronto para pedir à entidade o CNPJ certo (caixa de telas/_aviso.py)."""
    from regras import cnpj, contato
    from telas import _aviso
    if d.get("espera") == "nova_inscricao":
        for outra in _nova_inscricao_parecida(k, linha, base):
            st.success(f"Chegou uma inscrição com nome parecido: **{outra.get('nome_entidade')}** · CNPJ "
                       f"{cnpj.formatar(outra.get('cnpj')) or outra.get('cnpj')} · enviada em "
                       f"{str(outra.get('data_envio') or '—')[:10]}. Confira e, se for a mesma entidade, "
                       "clique em “Está certo, manter” aqui para tirar esta da lista.",
                       icon=":material/mark_email_unread:")
    nome = str(linha.get("nome_entidade") or "sua organização").strip()
    corpo = contato.modelo_cnpj(nome, cnpj.formatar(d.get("digitado")) or d.get("digitado"), d.get("status"),
                                str(linha.get("responsavel") or ""))

    def marcar(aviso):
        diags[k] = {**diags.get(k, d), **aviso}
        cnpj.salvar_diagnosticos(diags)
        nuvem.registrar("avisar_cnpj", {"inscricao": k, "status": d.get("status"), "espera": aviso["espera"]})
        st.session_state["_cnpj_diags"] = diags

    _aviso.caixa_email(f"cnpj_{k}", linha, contato.ASSUNTO_CNPJ, corpo, d, marcar)


def _sincronizar_wix():
    """Busca manual, escolhendo o formulário (ex.: o de outro ano, para teste)."""
    if not wix.ativo():
        return
    st.markdown("**Buscar de outro formulário do Wix**")
    st.caption("Puxa as inscrições direto do formulário. Os documentos NÃO vêm por aqui — "
               "no formulário eles são enviados por um link à parte.")

    form_id_sel = None
    try:
        forms = _wix_formularios()
    except Exception as erro:
        forms = []
        st.caption(f"Não consegui listar os formulários agora ({type(erro).__name__}).")
    if forms:
        nomes = {nome: fid for fid, nome in forms}
        escolha = st.selectbox(
            "De qual formulário puxar?", list(nomes.keys()), key="wix_form_sel",
            help="Para o teste com o ano passado, escolha o formulário de inscrição de 2026. "
                 "As perguntas que só existem este ano pontuam 0 automaticamente.")
        form_id_sel = nomes.get(escolha)

    if st.button("Buscar inscrições do Wix", key="wix_buscar", icon=":material/sync:"):
        with st.spinner("Buscando as inscrições no Wix…"):
            try:
                df, info = wix.sincronizar(form_id=form_id_sel)
                st.session_state["_wix_df"] = df
                st.session_state["_wix_info"] = info
                st.session_state.pop("_wix_erro", None)
            except Exception as e:
                st.session_state["_wix_df"] = None
                st.session_state["_wix_erro"] = str(e)
        st.rerun()
    if st.session_state.get("_wix_erro"):
        st.error(st.session_state["_wix_erro"])
    wdf = st.session_state.get("_wix_df")
    if wdf is not None and len(wdf):
        st.caption(st.session_state.get("_wix_info", ""))
        _processar_df(wdf, origem="Wix", sufixo="wix")


def _painel_base(base):
    n = len(base)
    if n == 0:
        st.info("Ainda não há inscrições na base. Elas chegam sozinhas do Wix assim que alguém se "
                "inscrever." if wix.ativo() else "A base está vazia. Suba um CSV para começar.")
        return

    novos = st.session_state.get("novos_cnpjs") or set()
    from regras import localidade  # "MG", "Minas Gerais" e "minas" contam como um estado só
    ufs = base["uf"].map(lambda v: localidade.uf(v)["uf"]).replace("", None).nunique() if "uf" in base.columns else 0
    _ui.resumo(("Inscrições", n), ("Estados", ufs), ("Novas nesta sessão", len(novos)))
    from regras.memoria import so_digitos
    q = st.text_input("Buscar inscrição", placeholder="Nome, cidade ou CNPJ", icon=":material/search:",
                      label_visibility="collapsed").strip()
    vis = base
    if q:
        campos = [c for c in ("nome_entidade", "cidade", "cnpj") if c in base]
        ok = base[campos].fillna("").astype(str).apply(
            lambda col: col.str.contains(q, regex=False, case=False)).any(axis=1)
        if "cnpj" in base and so_digitos(q):
            ok |= base["cnpj"].map(so_digitos).str.contains(so_digitos(q), regex=False)
        vis = base[ok]
    if vis.empty:
        st.info("Nenhuma inscrição corresponde à busca.")
    else:
        cols = [c for c in ["nome_entidade", "cnpj", "cidade", "uf", "data_envio", "data_fundacao"]
                if c in base.columns]
        st.dataframe(
            _para_exibir(vis[cols]).rename(columns={
                "nome_entidade": "Entidade", "cnpj": "CNPJ", "cidade": "Cidade",
                "uf": "UF", "data_envio": "Data de envio", "data_fundacao": "Fundação",
            }),
            width="stretch", hide_index=True, height=320,
        )

    col_a, col_b = st.columns(2)
    col_a.download_button(
        "Baixar base completa (CSV)", base.to_csv(index=False).encode("utf-8"),
        "base_case2027.csv", "text/csv", width="stretch",
    )
    with col_b.popover("Administrar base", width="stretch"):
        st.caption("Essa operação afeta todas as inscrições do ciclo, inclusive as que não aparecem na busca.")
        solicitar = st.button("Zerar base", width="stretch")
    if solicitar:
        st.session_state["_confirmar_zerar"] = True
    if st.session_state.get("_confirmar_zerar"):
        st.warning("Isto apaga TODAS as inscrições da base. Tem certeza?")
        z1, z2, _ = st.columns([1, 1, 3])
        if z1.button("Sim, zerar tudo", type="primary"):
            base_dados.limpar()
            nuvem.registrar("zerar_base", {"inscricoes_apagadas": len(base),
                                           "copia_de_seguranca": nuvem.ativo()})
            for k in ["dados", "mapa", "mapa_ok", "novos_cnpjs", "_confirmar_zerar",
                      "fase2_ms", "fase2_cnpjs"]:
                st.session_state.pop(k, None)
            st.cache_data.clear()
            st.rerun()
        if z2.button("Cancelar"):
            st.session_state["_confirmar_zerar"] = False
            st.rerun()


def _para_exibir(tabela):
    """Datas e estado legíveis na tela (a base guarda o formato técnico, que é o que
    o sistema usa para achar a inscrição mais recente)."""
    from regras.pontuacao import parse_data
    t = tabela.copy()
    if "data_envio" in t.columns:
        def _envio(v):
            s = str(v or "").strip()
            # só a data técnica do Wix (2026-11-05T19:29:29Z) tem hora; o resto é dd/mm/aaaa
            quando = pd.to_datetime(s, utc=True, errors="coerce") if re.match(r"\d{4}-\d{2}-\d{2}T", s) else pd.NaT
            if pd.isna(quando):
                d = parse_data(v)
                return d.strftime("%d/%m/%Y") if d else str(v or "")
            return quando.tz_convert("America/Sao_Paulo").strftime("%d/%m/%Y %H:%M")
        t["data_envio"] = t["data_envio"].map(_envio)
    if "data_fundacao" in t.columns:
        t["data_fundacao"] = t["data_fundacao"].map(
            lambda v: parse_data(v).strftime("%d/%m/%Y") if parse_data(v) else str(v or ""))
    if "uf" in t.columns:
        t["uf"] = t["uf"].astype(str).str.strip().str.upper()
    return t
