# -*- coding: utf-8 -*-
"""
Tela 3 — Documental (Fase 2)
============================
O pool das melhores (por padrão 30) passa pela conferência de documentos.

  1. Quadro do pool — todas de uma vez, com um quadradinho por documento
     (Cartão CNPJ, Estatuto, Ata): tudo à vista, sem abrir uma por uma.
  2. Análise em lote — o sistema busca os documentos no Wix (pelo CNPJ, depois
     e-mail, depois nome) e analisa uma por uma sozinho. O resultado fica SALVO
     no processo: não precisa refazer ao voltar à tela.
  3. Detalhe — ao clicar numa linha, três cartões com o porquê de cada item e
     as ações: aprovar, pedir o documento que falta, excluir com motivo.

Aprovando, segue para a entrevista; excluindo, a próxima do ranking entra.
"""
import datetime as dt
import json
import io
import os
import re
import unicodedata
import zipfile

import pandas as pd
import streamlit as st

import tema
from telas import _calculo, _ui
from regras import contato, funil, nuvem, wix
from regras import processo as proc
from regras.memoria import so_digitos
from leitura import conferencia, ia, resumo
from leitura import parecer as parecer_mod
from leitura import texto as texto_mod

# Documentos de exemplo para testar a análise sem documentos reais.
_EXEMPLOS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "dados_exemplo", "documentos")
_EXEMPLOS = {"cartao_cnpj": "cartao_cnpj_EXEMPLO.pdf",
             "estatuto": "estatuto_EXEMPLO.pdf", "ata": "ata_EXEMPLO.pdf"}


def _carregar_exemplos():
    out = {}
    for g, nome in _EXEMPLOS.items():
        caminho = os.path.join(_EXEMPLOS_DIR, nome)
        if os.path.exists(caminho):
            with open(caminho, "rb") as fh:
                out[g] = [(nome, fh.read())]
        else:
            out[g] = []
    return out


# Itens da conferência (guardados em doc_check ao aprovar — outras telas leem).
CRITERIOS = {
    "Cartão CNPJ": [("cnpj_receita", "Emitido pela Receita Federal"),
                    ("cnpj_1ano", "Mais de 1 ano de funcionamento")],
    "Estatuto": [("est_finalidade", "Finalidade esportiva"),
                 ("est_cartorio", "Registrado em cartório")],
    "Ata": [("ata_vigencia", "Mandato da diretoria vigente"),
            ("ata_cartorio", "Registrada em cartório")],
}
_TODAS = [(k, rot) for grupo in CRITERIOS.values() for (k, rot) in grupo]

_DOCS = [("cartao", "Cartão CNPJ", ":material/badge:"),
         ("estatuto", "Estatuto", ":material/menu_book:"),
         ("ata", "Ata da diretoria", ":material/groups:")]
# Selo em palavra (não só cor — acessibilidade) e a cor do badge do Streamlit.
_SELO = {"verde": ("Sim", "green"), "amarelo": ("Conferir", "orange"),
         "vermelho": ("Não", "red"), "cinza": ("Falta", "gray")}
_SITUACAO_COR = {"Aprovada": "verde", "Apto": "verde", "Apto com ajustes": "amarelo",
                 "Não apto": "vermelho", "Não analisada": "cinza", "Sem documentos": "vermelho"}
# Resultado do parecer, nas palavras da conferência (a decisão final é do mentor).
_SITUACAO_POR_RESULTADO = {"APTO": "Apto", "APTO_COM_AJUSTES": "Apto com ajustes", "NAO_APTO": "Não apto"}


def _md(texto):
    """Texto vindo de formulário/documento, seguro para st.markdown: não vira
    link, negrito, HTML nem badge (escapa a pontuação de marcação)."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~$:])", r"\\\1", str(texto or ""))


def _salvar_e_recarregar(msg=None):
    _calculo.salvar_estado()
    if msg:
        st.session_state["_doc_msg"] = msg
    st.rerun()


# ------------------------------------------------------------------ dados

@st.cache_data(ttl=300, show_spinner="Lendo os envios de documentos no Wix…")
def _envios_wix():
    """Envios com documentos (só nomes e links, sem baixar). Procura no formulário
    de documentos E no próprio formulário de inscrição (em 2027 os anexos vêm na
    inscrição) — assim funciona mesmo com o form_docs antigo nos Secrets."""
    try:
        envios = wix.envios_com_documentos()
        return envios, ""
    except Exception as erro:
        print(f"[documental] Wix indisponível ({type(erro).__name__})")
        return [], "Não consegui ler os documentos no Wix agora."


def _contatos(dados):
    """CNPJ (dígitos) -> e-mails da inscrição (responsável primeiro)."""
    out = {}
    for _, row in dados.iterrows():
        d = so_digitos(row.get("cnpj", ""))
        if d:
            out[d] = [str(row.get(k, "") or "").strip() for k in ("email", "email_institucional")
                      if "@" in str(row.get(k, "") or "")]
    return out


def _versao(envio):
    return f"{envio.get('_id')}|{envio.get('_data')}"


def _auto_atual(reg, dig):
    """Resumo da análise com as REGRAS ATUAIS: se há a leitura da IA guardada, as regras
    são reaplicadas sobre ela (mudou uma regra, o quadro acompanha sem nova leitura)."""
    from regras.doc_status import leitura_atual
    auto, lido = reg.get("doc_auto"), leitura_atual(reg)
    if not (auto and lido and lido.get("leitura")):
        return auto
    try:
        from leitura import regras_ia, resumo_ia
        data_env, cid = _inscricao(dig)
        from regras import receita  # cartão de outra data confirmado na Receita vale (08/12/2026)
        av = regras_ia.avaliar(lido["leitura"], cnpj=dig, data_inscricao=data_env, cidade_uf=cid,
                               receita=receita.carregar_todas().get(dig))
        return {**auto, **resumo_ia.compacto(av, lido["leitura"], {"modelo": lido.get("modelo")})}
    except Exception as erro:  # nunca derruba o quadro: fica o resumo salvo
        print(f"[documental] reaplicar regras ({type(erro).__name__})")
        return auto


def _situacao(pool, estado, ligacoes, wix_ok):
    """Uma linha por entidade do pool: envio no Wix, resumo salvo e o que falta."""
    linhas = []
    for r in pool.to_dict("records"):
        dig = r["dig"]
        reg = estado.get(dig, {})
        auto = _auto_atual(reg, dig)
        status = reg.get("doc_status", "pendente")
        envio, como = ligacoes.get(dig, (None, None))

        from regras.monitor import precisa_ler
        precisa = bool(envio) and precisa_ler(reg, _versao(envio), True)
        novo = bool(envio and auto and auto.get("origem") == "wix"
                    and auto.get("versao") != _versao(envio))

        if envio:
            n = len(wix.grupos_enviados(envio))
            docs = (f"{n} de 3", "verde" if n == 3 else "amarelo")
        elif auto and auto.get("origem") == "manual":
            docs = ("enviados à mão", "verde")
        elif wix_ok:
            docs = ("não enviou", "vermelho")
        else:
            docs = ("—", "cinza")

        if precisa and auto and not novo:
            situacao = "Só OCR · falta análise"
        elif status == "aprovada":
            situacao = "Aprovada"
        elif auto:
            situacao = _SITUACAO_POR_RESULTADO.get(auto.get("resultado"), "Apto com ajustes")
        elif envio or not wix_ok:
            situacao = "Não analisada"
        else:
            situacao = "Sem documentos"

        def doc(chave, auto=auto):
            d = (auto or {}).get(chave) or {}
            return (d.get("curto", "—"), d.get("cor", "cinza")) if auto else ("—", "cinza")

        linhas.append({"dig": dig, "nome": r["Entidade"], "pos": int(r["pos_pool"]), "nota": int(r["Nota"]),
                       "envio": envio, "como": como, "auto": auto, "status": status, "precisa": precisa, "novo": novo,
                       "docs": docs, "cartao": doc("cartao"), "estatuto": doc("estatuto"), "ata": doc("ata"),
                       "situacao": "Reenvio · revisar" if novo else situacao})
    return linhas


def _guardar(reg, analise, arquivos, origem, como, versao, info_ia=None):
    """Salva no processo o resumo compacto da análise (sem os arquivos).
    analise = (resumo_compacto, para_salvar) — da IA ou da leitura antiga.
    info_ia (só na leitura pela IA): a leitura completa vai para doc_leitura, de
    onde sai o relatório da entidade sem pagar uma nova leitura."""
    if not (info_ia and info_ia.get("leitura")) and (reg.get("doc_leitura") or {}).get("leitura"):
        raise ValueError("OCR não substitui uma leitura estruturada.")
    r, salvar = analise
    r = dict(r)
    hoje = dt.date.today().strftime("%d/%m/%Y")
    r.update(origem=origem, como=como or "", versao=versao, data=hoje,
             arquivos=[n for lst in arquivos.values() for n, _ in lst])
    reg["doc_auto"] = r
    reg["doc_parecer"] = salvar
    if info_ia and info_ia.get("leitura"):
        reg["doc_leitura"] = {"leitura": info_ia["leitura"], "modelo": info_ia.get("modelo"), "data": hoje,
                              "segundos": info_ia.get("segundos"), "custo_usd": info_ia.get("custo_usd")}
    else:
        reg.pop("doc_leitura", None)  # leitura antiga: não há relatório da IA para estes arquivos


def _relatorio(reg, dig, nome, insc=None, embutido=False):
    """HTML do relatório da entidade (da leitura da IA guardada) ou None.
    insc = (data_inscricao, cidade_uf) já lidos, quando chamado fora do script da tela."""
    from regras.doc_status import leitura_atual
    lido = leitura_atual(reg)
    if not lido:
        return None
    from leitura import relatorio
    data_env, cid = insc if insc is not None else _inscricao(dig)
    from regras import receita
    return relatorio.montar(nome, lido["leitura"], {"modelo": lido.get("modelo")}, cnpj=_cnpj_fmt(dig),
                            cidade_uf=cid, data_inscricao=data_env, data_leitura=lido.get("data"),
                            embutido=embutido, receita=receita.carregar_todas().get(so_digitos(dig)))


def _cnpj_fmt(dig):
    d = so_digitos(dig)
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}" if len(d) == 14 else d


def _nome_arquivo(nome):
    base = re.sub(r"[^A-Za-z0-9]+", "-", unicodedata.normalize("NFKD", str(nome)).encode("ascii", "ignore")
                  .decode()).strip("-").lower()[:60]
    return f"conferencia-documental-{base or 'entidade'}.html"


def _inscricao(dig):
    """Data de envio da inscrição e cidade/UF da entidade (para as regras da IA)."""
    dados = st.session_state.get("dados")
    if dados is None or "cnpj" not in dados:
        return None, None
    lin = dados[dados["cnpj"].map(so_digitos) == dig]
    if len(lin) == 0:
        return None, None
    lin = lin.iloc[-1]
    from regras.pontuacao import parse_data
    data_env = parse_data(lin.get("data_envio", "")) if "data_envio" in lin else None
    cid = "/".join(str(lin.get(k, "") or "").strip() for k in ("cidade", "uf") if str(lin.get(k, "") or "").strip())
    return data_env, cid or None


def _analisar(arquivos, dig, nome, progresso=None):
    """Lê os documentos: pela IA (o PDF inteiro) quando ligada; se a IA estiver
    desligada ou falhar, pela leitura antiga (OCR + palavras).
    Devolve ((resumo, para_salvar), parecer_antigo_ou_None, aviso_ou_None, info_ia_ou_None)."""
    aviso = None
    if conferencia.ia_ligada():
        if progresso:
            progresso("a IA está lendo os documentos…", 0.1)
        data_env, cid = _inscricao(dig)
        r, salvar, info = conferencia.analisar_ia(arquivos, dig, nome, data_inscricao=data_env, cidade_uf=cid)
        if r is not None:
            return (r, salvar), None, None, info
        aviso = f"Leitura pela IA indisponível ({info.get('erro')}); usei a leitura automática antiga."
    p = conferencia.analisar(arquivos, dig, nome, progresso=progresso)
    return (resumo.compacto(p), conferencia.resumo_para_salvar(p)), p, aviso, None


# ------------------------------------------------------------------ tela

def vinculos(dados, f):
    """Consulta os anexos uma vez e compartilha a associação entre início e prontuários."""
    wix_ok, envios = wix.ativo(), []
    if wix_ok:
        envios, erro = _envios_wix()
        if erro:
            st.warning(erro + " Tente de novo em instantes.")
            wix_ok = False
    contatos = _contatos(dados)
    # Liga os envios de documentos considerando a base inteira (não só o pool):
    # um envio vai para a entidade de nome mais parecido, esteja ela no pool ou não.
    ids = {so_digitos(c): str(i or "") for c, i in zip(dados.get("cnpj", []), dados.get("id_envio", []))}
    ligacoes = wix.ligar(envios, [{"chave": d, "id_envio": ids.get(d, ""), "cnpj": d,
                                   "emails": contatos.get(d, []), "nome": n}
                                  for d, n in zip(f["dig"], f["Entidade"])]) if envios else {}
    return wix_ok, contatos, ligacoes


def mostrar():
    from telas import inicio
    _ui.cabecalho(3)
    ss = st.session_state
    filtro = ss.pop("_abrir_filtro", None)
    abrir = ss.pop("_abrir_cnpj", None)
    if filtro or abrir:
        ss["_doc_sel"] = abrir
        ss["_filtro_doc"] = filtro or "Todas"
        ss["_busca_doc"] = ""
        ss["_quadro_v"] = ss.get("_quadro_v", 0) + 1
    if filtro:
        ss.pop("_origem_ranking", None)

    dados = st.session_state.get("dados")
    if dados is None or not st.session_state.get("mapa_ok"):
        st.info("Ainda não há inscrições. Elas chegam sozinhas do Wix na etapa Inscrições.")
        return

    mapa = st.session_state["mapa"]
    vagas = int(st.session_state.get("vagas", 10))
    pool_size = int(st.session_state.get("pool_fase2", 30))
    f = _calculo.funil_df(dados, mapa, vagas, pool_size)
    eliminadas = f[f["Situação"] == "Eliminada"]
    if ss.get("_doc_sel") and ss["_doc_sel"] in set(eliminadas["dig"]):
        abrir = ss.pop("_doc_sel")
        ss["doc_area"] = "Eliminadas"
        ss["elim_org"] = abrir
    pool = funil.pool_documental(f)
    if len(pool) == 0 and eliminadas.empty:
        st.info("Nenhuma organização na análise. Confira o Ranking.")
        _banco_descartadas(f)
        return

    msg = st.session_state.pop("_doc_msg", None)
    if msg:
        (st.warning if ss.pop("_doc_alerta", False) else st.success)(msg)

    estado = _calculo.estado()
    wix_ok, contatos, ligacoes = vinculos(dados, f)
    linhas = _situacao(pool, estado, ligacoes, wix_ok)

    docs = _calculo._docs(dados)
    posicoes = dict(zip(pool["dig"], pool["Posição"]))
    for linha in linhas:
        linha["ranking"] = posicoes.get(linha["dig"])
    equipe = {d for d in pool["dig"] if docs.get(d, {}).get("confira")}
    sem_posicao = set(pool.loc[pool["Posição"].isna(), "dig"])
    opcoes = ["Todas", "Na fila", "Conferir", "Sem posição", "Reenvios"]
    selecionada = ss.get("_doc_sel")
    if not selecionada:
        if filtro:
            ss["doc_area"] = "Organizações"
        secao = st.segmented_control("Área", ["Organizações", "Avisos", "Eliminadas", "Consulta CNPJ", "Leitura manual",
                                              "Relatórios", "Descartadas"],
                                     default="Organizações", key="doc_area", label_visibility="collapsed")
        if secao == "Avisos":
            from telas import _avisos_docs
            _avisos_docs.tela(dados, f)
            return
        if secao == "Eliminadas":
            _eliminadas(eliminadas, estado, dados, f)
            return
        if secao == "Consulta CNPJ":
            from telas.resultado import consulta_cnpj
            consulta_cnpj(dados, f)
            return
        if secao == "Leitura manual":
            inicio.sinal()
            _lote(linhas, estado)
            return
        if secao == "Relatórios":
            _baixar_todos(linhas, estado)
            st.caption("Para revisar uma organização, abra o filtro Conferir em Organizações.")
            return
        if secao == "Descartadas":
            _banco_descartadas(f)
            return
        _metricas(linhas, f, wix_ok)
        c, b, a = st.columns([2, 3, 1], gap="small", vertical_alignment="bottom")
        if filtro:
            ss["doc_filtro"] = filtro
            ss["doc_busca"] = ""
        ss["_filtro_doc"] = c.selectbox("Mostrar", opcoes, index=opcoes.index(ss.get("_filtro_doc", "Todas")),
                                        key="doc_filtro", label_visibility="collapsed")
        ss["_busca_doc"] = b.text_input("Organização ou CNPJ", value=ss.get("_busca_doc", ""),
                                         key="doc_busca", placeholder="Nome ou CNPJ", icon=":material/search:",
                                         label_visibility="collapsed").strip()
        if a.button("Atualizar", help="Consultar os anexos do Wix e reler as análises salvas.", width="stretch"):
            _envios_wix.clear()
            ss.pop("processo", None)
            st.rerun()
    busca = ss.get("_busca_doc", "").casefold()
    filtro = ss.get("_filtro_doc", "Todas")
    visiveis = [l for l in linhas if
                (not busca or busca in l["nome"].casefold() or
                 (so_digitos(busca) and so_digitos(busca) in l["dig"])) and
                {"Todas": True, "Na fila": l["precisa"], "Conferir": l["dig"] in equipe,
                 "Sem posição": l["dig"] in sem_posicao, "Reenvios": l["novo"]}[filtro]]
    if not selecionada:
        if not visiveis:
            st.info("Nenhuma organização neste filtro." if wix_ok else "Wix indisponível. Fila não confirmada.")
        elif _quadro(visiveis):
            ss["_fila_doc"] = [l["dig"] for l in visiveis]
            st.rerun()
        return

    por_id = {l["dig"]: l for l in linhas}
    if abrir:
        ss["_fila_doc"] = list(por_id)
    fila = [d for d in ss.get("_fila_doc", list(por_id)) if d in por_id]
    if selecionada not in fila:
        ss.pop("_doc_sel", None)
        ss["_quadro_v"] = ss.get("_quadro_v", 0) + 1
        st.rerun()
    i = fila.index(selecionada)
    voltar, ant, pos, prox = st.columns([2, 1, 1, 1], vertical_alignment="center")
    origem = ss.get("_origem_ranking") and 2 in _ui.PAGINAS
    if voltar.button("Voltar ao Ranking" if origem else "Voltar à lista", icon=":material/arrow_back:"):
        ss.pop("_doc_sel", None)
        ss["_quadro_v"] = ss.get("_quadro_v", 0) + 1
        if origem:
            ss.pop("_origem_ranking", None)
            st.switch_page(_ui.PAGINAS[2])
        st.rerun()
    pos.caption(f"{i + 1} de {len(fila)}")
    if ant.button("Anterior", disabled=i == 0):
        ss["_doc_sel"] = fila[i-1]
        st.rerun()
    if prox.button("Próxima", disabled=i == len(fila)-1):
        ss["_doc_sel"] = fila[i+1]
        st.rerun()
    if sum(l["dig"] == selecionada for l in linhas) != 1 or not selecionada:
        st.error("CNPJ ausente ou repetido. Resolva o cadastro em Inscrições antes de decidir.")
        return
    _detalhe(f, por_id[selecionada], estado, contatos)


def _pontos_lidos(auto):
    """Frases do que não ficou OK na leitura ("Cartão CNPJ: ..."), para o e-mail."""
    return [f"{titulo}: {texto}" for chave, titulo, _ in _DOCS
            for cor, texto, *_ in ((auto or {}).get(chave) or {}).get("linhas", []) if cor != "verde"]


def _avisar_documentos(linhas, dados):
    """E-mail pronto para cada organização já lida, com os pontos que a leitura encontrou."""
    from regras import avisos
    from telas import _aviso
    lidas = [l for l in linhas if l["auto"] and l["status"] == "pendente" and _pontos_lidos(l["auto"])]
    if not lidas:
        return
    feitos = avisos.carregar("documentos")
    sem_aviso = sum(1 for l in lidas if not (feitos.get(l["dig"]) or {}).get("avisada_em"))
    titulo = f"Avisar as organizações sobre os documentos · {len(lidas)} com pontos a resolver"
    if sem_aviso:
        titulo += f" · {sem_aviso} sem aviso"
    with st.expander(titulo, icon=":material/forward_to_inbox:"):
        st.caption("Para cada organização já lida: o e-mail vem pronto com o que a leitura encontrou "
                   "(o que falta ou precisa corrigir). Confira, edite se quiser e abra no Outlook.")
        rotulos = {l["dig"]: f"{l['pos']}º · {l['nome']} · {l['situacao']}{_aviso.titulo_espera(feitos.get(l['dig']))}"
                   for l in sorted(lidas, key=lambda x: x["pos"])}
        dig = st.selectbox("Organização", list(rotulos), format_func=rotulos.get, key="avisar_docs_org")
        linha = next(l for l in lidas if l["dig"] == dig)
        pontos = _pontos_lidos(linha["auto"])
        for ponto in pontos:
            st.markdown(f"- {ponto}")
        base = dados[dados["cnpj"].map(so_digitos) == dig]
        row = base.iloc[-1].to_dict() if len(base) else {}
        corpo = contato.modelo_documentos_lidos(linha["nome"], pontos, str(row.get("responsavel") or ""),
                                                nao_apto=linha["auto"].get("resultado") == "NAO_APTO")
        extra = {"cnpj": dig, "nome": linha["nome"]}
        zap = contato.modelo_whatsapp_documentos(linha["nome"], pontos, str(row.get("responsavel") or ""))
        _aviso.caixa_email(f"docs_{dig}", row, contato.ASSUNTO_DOCUMENTOS, corpo, feitos.get(dig),
                           lambda aviso, d=dig: avisos.marcar("documentos", d, {**aviso, **extra}),
                           whatsapp=zap)


def _metricas(linhas, f, wix_ok):
    com_docs = sum(1 for l in linhas if l["envio"] or (l["auto"] and l["auto"].get("origem") == "manual"))
    _ui.resumo(("Na análise", len(linhas)), ("Com anexos", com_docs if wix_ok else "—"),
               ("A ler", sum(1 for l in linhas if l["precisa"]) if wix_ok else "—"),
               ("Aprovadas pela equipe", sum(l["status"] == "aprovada" for l in linhas)))
    if not wix_ok:
        st.warning("Anexos do Wix indisponíveis. Tente atualizar ou abra a ficha para enviar arquivos.")


_CUSTO_IA = {"claude-opus-5-5": 0.28, "claude-sonnet-5-5": 0.11}
_LER_JUNTAS = 4          # quantas a IA lê ao mesmo tempo
_FIM_INSCRICOES = dt.date(2027, 1, 15)


def _quando_br(iso):
    try:
        return pd.to_datetime(iso, utc=True).tz_convert("America/Sao_Paulo").strftime("%d/%m/%Y às %H:%M")
    except Exception:
        return "—"


def _trava():
    """Mostra a trava da leitura e devolve True se a leitura está liberada.
    Bloqueada por padrão: só a liberação (com confirmação) abre os botões de leitura."""
    from regras import liberacao
    est = liberacao.estado()
    if est.get("erro"):
        st.error(est["erro"])
        return False
    if est.get("liberada"):
        c = st.columns([4, 1], vertical_alignment="center")
        c[0].success(f"Leitura liberada em {_quando_br(est.get('quando'))} ({est.get('por', '—')}).",
                     icon=":material/lock_open:")
        if c[1].button("Bloquear de novo", icon=":material/lock:", key="trava_bloquear", width="stretch"):
            liberacao.definir(False, nuvem.quem())
            st.rerun()
        return True
    st.warning("A leitura dos documentos está **bloqueada**. Enquanto isso, o sistema só acompanha quem "
               "enviou documentos; ninguém da equipe consegue mandar ler. Libere quando as inscrições "
               f"terminarem ({_FIM_INSCRICOES:%d/%m/%Y}).", icon=":material/lock:")
    with st.popover("Liberar a leitura", icon=":material/lock_open:"):
        st.markdown("Ao liberar, a equipe passa a poder mandar ler os documentos (pela IA, com custo). "
                    "Dá para bloquear de novo a qualquer momento. Fica registrado quem liberou e quando.")
        ok = st.checkbox("As inscrições terminaram e quero liberar a leitura", key="trava_conf")
        if st.button("Liberar agora", type="primary", disabled=not ok, key="trava_liberar"):
            liberacao.definir(True, nuvem.quem())
            st.session_state.pop("trava_conf", None)
            st.rerun()
    return False


def _lote(linhas, estado):
    """Leitura dos documentos — SÓ quando a Karine liberar e mandar (nunca sozinha):
    escolhe quantas (as mais bem colocadas primeiro) e vê o custo antes."""
    pend = sorted((l for l in linhas if l["precisa"]), key=lambda l: l["pos"])
    st.subheader(f"Leitura manual · {len(pend)} na fila")
    with st.container(border=True):
        if not _trava():
            if pend:
                st.caption(f"{len(pend)} entidade(s) já enviaram documentos e esperam a liberação.")
            return
        if not pend:
            st.caption("Nenhuma entidade com documentos esperando leitura.")
            return
        st.caption(f"{len(pend)} entidade(s) com documentos ainda não lidos pela IA (nunca lidos, "
                   "lidos só pela leitura antiga ou que mandaram arquivos novos). Este lote manual só começa "
                   "quando você mandar.")
        if dt.date.today() <= _FIM_INSCRICOES:
            st.info(f"As inscrições vão até {_FIM_INSCRICOES:%d/%m/%Y}. Ler antes disso gasta crédito com "
                    "entidades que ainda podem sair do pool.", icon=":material/event:")
        ia_on = conferencia.ia_ligada()
        modelo = (ia._cfg().get("modelo_documentos") or "claude-opus-5-5") if ia_on else None
        n = st.number_input("Quantas ler agora (as mais bem colocadas primeiro)", min_value=1,
                            max_value=len(pend), value=min(10, len(pend)), step=1, key="doc_qtd", width=320)
        if ia_on:
            custo = n * _CUSTO_IA.get(modelo, 0.28)
            minutos = max(1, -(-n // _LER_JUNTAS)) * 1.2
            st.markdown(f":material/payments: Custo estimado **US$ {custo:.2f}**".replace(".", ",")
                        + f" · :material/schedule: cerca de **{minutos:.0f} min**")
        else:
            st.markdown(f":material/schedule: Leitura gratuita, cerca de **{n * 2} min** · leitura por IA "
                        "desligada: vai a extração de texto (OCR), que não conclui a avaliação documental.")
        escolhidas = pend[:n]
        st.caption("Vão ser lidas: " + " · ".join(f"{l['pos']}º {l['nome']}" for l in escolhidas))
        ok = st.checkbox("Confirmo a leitura" + (" e o custo estimado" if ia_on else ""), key="doc_conf")
        if not st.button(f"Ler {n} entidade(s)", type="primary", icon=":material/play_arrow:",
                         disabled=not ok, key="doc_ler"):
            return
    st.session_state.pop("doc_conf", None)  # cada leitura pede nova confirmação
    if ia_on:
        _lote_ia(escolhidas, estado)
    else:
        _lote_antigo(escolhidas, estado)


def _baixar_todos(linhas, estado):
    """Um .zip com o relatório de cada entidade do pool já lida pela IA."""
    lidas = [l for l in linhas if (estado.get(l["dig"]) or {}).get("doc_leitura")]
    if not lidas:
        return
    # Dados da inscrição lidos AQUI (o zip é montado só no clique, fora do script da tela).
    insc = {l["dig"]: _inscricao(l["dig"]) for l in lidas}

    def _zip():
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for l in lidas:
                html_rel = _relatorio(estado[l["dig"]], l["dig"], l["nome"], insc=insc[l["dig"]])
                if html_rel:
                    z.writestr(f"{l['pos']:02d}-{_nome_arquivo(l['nome'])}", html_rel)
        buf.seek(0)
        return buf

    st.download_button(f"Baixar os relatórios das {len(lidas)} entidades lidas pela IA (.zip)", _zip,
                       "relatorios-conferencia-documental.zip", "application/zip",
                       icon=":material/folder_zip:", on_click="ignore", key="rel_todos")


def _lote_ia(escolhidas, estado):
    """IA lendo várias ao mesmo tempo. O que a IA não conseguir vai para a leitura antiga."""
    import concurrent.futures as cf
    insc = {l["dig"]: _inscricao(l["dig"]) for l in escolhidas}  # sessão: só aqui, fora das threads

    def trabalho(l):
        arquivos = wix.baixar_envio(l["envio"])
        if not any(arquivos.values()):
            raise RuntimeError("nenhum arquivo baixado")
        data_env, cid = insc[l["dig"]]
        r, salvar, info = conferencia.analisar_ia(arquivos, l["dig"], l["nome"],
                                                  data_inscricao=data_env, cidade_uf=cid)
        return arquivos, r, salvar, info

    barra = st.progress(0.0, text=f"A IA está lendo {len(escolhidas)} entidade(s)…")
    feitas, falhas, sobra, gasto = 0, [], [], 0.0
    with cf.ThreadPoolExecutor(max_workers=_LER_JUNTAS) as ex:
        futuros = {ex.submit(trabalho, l): l for l in escolhidas}
        for fut in cf.as_completed(futuros):
            l = futuros[fut]
            try:
                arquivos, r, salvar, info = fut.result()
                gasto += info.get("custo_usd") or 0
                if r is None:
                    sobra.append(l)
                else:
                    _guardar(proc.registro(estado, l["dig"]), (r, salvar), arquivos, "wix", l["como"],
                             _versao(l["envio"]), info_ia=info)
                    _calculo.salvar_estado()  # a cada entidade: fechar a tela não perde o que já foi feito
            except Exception as erro:
                print(f"[documental] leitura IA falhou ({type(erro).__name__})")
                falhas.append(l["nome"])
            feitas += 1
            barra.progress(feitas / len(escolhidas), text=f"{feitas} de {len(escolhidas)} lidas…")
    barra.empty()
    msg = f"{len(escolhidas) - len(falhas) - len(sobra)} de {len(escolhidas)} lidas pela IA (gasto ~US$ {gasto:.2f})."
    if falhas:
        msg += " Não consegui baixar/ler: " + ", ".join(falhas) + " — abra o detalhe e confira."
    st.session_state["_doc_msg"] = msg
    st.session_state["_doc_alerta"] = bool(falhas or sobra)
    if sobra:  # IA fora do ar ou sem crédito: lê essas pela leitura antiga
        _lote_antigo(sobra, estado, prefixo=msg + " As demais foram pela leitura antiga (IA indisponível).")
        return
    st.rerun()


def _lote_antigo(pend, estado, prefixo=""):
    barra = st.progress(0.0, text="Começando…")
    n, falhas, avisos = len(pend), [], set()
    for i, l in enumerate(pend):
        def _prog(txt, frac, i=i, nome=l["nome"]):
            barra.progress(min((i + frac) / n, 1.0), text=f"{i + 1} de {n} · {nome}: {txt}")
        try:
            _prog("baixando os documentos do Wix…", 0.0)
            arquivos = wix.baixar_envio(l["envio"])
            if not any(arquivos.values()):
                raise RuntimeError("nenhum arquivo baixado")
            p = conferencia.analisar(arquivos, l["dig"], l["nome"], progresso=_prog)  # leitura antiga (grátis)
            analise = (resumo.compacto(p), conferencia.resumo_para_salvar(p))
            _guardar(proc.registro(estado, l["dig"]), analise, arquivos, "wix", l["como"], _versao(l["envio"]))
            _calculo.salvar_estado()  # a cada entidade: fechar a tela não perde o que já foi feito
        except Exception as erro:
            print(f"[documental] lote: falhou a entidade {i + 1} de {n} ({type(erro).__name__})")
            falhas.append(l["nome"])
    barra.empty()
    msg = (prefixo + " " if prefixo else "") + f"{n - len(falhas)} de {n} com texto extraído por OCR. Ainda falta a análise estruturada para o Ranking."
    if falhas:
        msg += " Não consegui ler: " + ", ".join(falhas) + " — abra o detalhe e confira à mão."
    if avisos:
        msg += " " + " ".join(sorted(avisos))
    st.session_state["_doc_msg"] = msg
    st.session_state["_doc_alerta"] = True
    st.rerun()


def _quadro(linhas):
    """Quadro do pool com um quadradinho colorido por documento. Devolve o CNPJ
    (dígitos) da linha escolhida, ou None."""
    df = pd.DataFrame([{"Nº": l["ranking"], "Entidade": l["nome"], "Nota": l["nota"],
                        "Documentos": l["docs"][0], "Cartão": l["cartao"][0], "Estatuto": l["estatuto"][0],
                        "Ata": l["ata"][0], "Situação": l["situacao"]} for l in linhas])
    cores = pd.DataFrame([{"Documentos": l["docs"][1], "Cartão": l["cartao"][1], "Estatuto": l["estatuto"][1],
                           "Ata": l["ata"][1], "Situação": _SITUACAO_COR.get(l["situacao"], "cinza")}
                          for l in linhas])

    def _pinta(col):
        return [f"background-color:{tema.COR_STATUS[c][0]};color:{tema.COR_STATUS[c][1]}" for c in cores[col.name]]

    st.caption(f"{len(linhas)} organizações · Selecione uma linha para abrir o prontuário.")
    versao = st.session_state.get("_quadro_v", 0)
    ev = st.dataframe(
        df[["Nº", "Entidade", "Situação", "Nota", "Documentos", "Cartão", "Estatuto", "Ata"]].style.apply(
            _pinta, subset=list(cores.columns)),
        hide_index=True, width="stretch", height=min(36 * (len(df) + 1) + 4, 390),
        on_select="rerun", selection_mode="single-row", key=f"quadro_doc_{versao}",
        column_config={"Nº": st.column_config.NumberColumn("Pos.", width="small", help="Posição no Ranking. Em branco para quem ainda não tem posição."),
                       "Nota": st.column_config.NumberColumn("Nota", width="small"),
                       "Entidade": st.column_config.TextColumn("Organização", width=235),
                       "Situação": st.column_config.TextColumn("Situação", width=160)},
    )
    rows = ev.selection.rows if ev else []
    if rows:
        st.session_state["_doc_sel"] = linhas[rows[0]]["dig"]
    sel = st.session_state.get("_doc_sel")
    if rows and not sel:
        st.warning("Essa inscrição não tem CNPJ. Confira o cadastro em Inscrições.")
    return sel if any(l["dig"] == sel for l in linhas) else None


# ------------------------------------------------------------------ detalhe

def _cartao_novo(dig, nome, pede_receita=False):
    """Cartão CNPJ enviado com outra data: mostra que o sistema tirou um novo na Receita (e o comprovante)."""
    from regras import receita
    consulta = receita.carregar_todas().get(so_digitos(dig))
    if not consulta:
        # (21/12/2026) cartão faltando ou de outra data: tirar o cartão na Receita daqui mesmo
        if pede_receita:
            c = st.columns([4, 1], vertical_alignment="center")
            c[0].info("O cartão CNPJ não veio ou é de outra data. A consulta na Receita vale no lugar dele "
                      "(ATIVA e associação).", icon=":material/badge:")
            if c[1].button("Consultar na Receita", icon=":material/travel_explore:", width="stretch",
                           key=f"receita_{dig}"):
                with st.spinner("Consultando na Receita..."):
                    r = receita.consultar([so_digitos(dig)], quem=st.session_state.get("usuario", ""))
                _calculo._externos.clear()
                ok = any(r.values())
                st.session_state["_doc_msg"] = ("Consulta na Receita feita: o resultado já foi recalculado."
                                                if ok else "A Receita não respondeu agora. Tente de novo.")
                st.rerun()
        return
    c = st.columns([4, 1], vertical_alignment="center")
    c[0].success(receita.resumo(consulta) + ". Vale no lugar do cartão (não enviado ou de outra data).",
                 icon=":material/verified:")
    try:
        c[1].download_button("Ver cartão novo", receita.comprovante_pdf(dig, consulta, nome),
                             f"cartao_cnpj_receita_{so_digitos(dig)}.pdf", "application/pdf",
                             icon=":material/picture_as_pdf:", key=f"cartao_novo_{dig}", on_click="ignore",
                             width="stretch", help="Comprovante da consulta na Receita (PDF).")
    except Exception as erro:  # sem a fonte do PDF: fica só o aviso
        print(f"[documental] comprovante ({type(erro).__name__})")


def _detalhe(f, linha, estado, contatos):
    dig = linha["dig"]
    r = f[f["dig"] == dig].iloc[0]
    reg = proc.registro(estado, dig)
    auto = _auto_atual(reg, dig)

    with st.container(border=True):
        st.subheader(str(r["Entidade"]))
        _mostrar_revisao(reg)
        st.caption(f"{_cnpj_fmt(dig)} · {linha['situacao']}")
        if linha["envio"]:
            origem = f"no Wix (ligados pelo {linha['como']})"
        elif auto and auto.get("origem") == "manual":
            origem = f"enviados à mão em {auto.get('data', '—')}"
        else:
            origem = "consulta indisponível" if linha["docs"][0] == "—" else "não encontrados no Wix"
        pos = f"posição {int(r['Posição'])}" if pd.notna(r['Posição']) else "sem posição (pendente)"
        st.caption(f"Nota {int(r['Nota'])} · {pos} · {_md(r['Cidade'])}/{r['UF']} · "
                   f"documentos {origem}" + (f" · analisados em {auto.get('data')}" if auto else ""))
        if not linha["envio"] and not auto:
            st.caption("Não foi possível confirmar os anexos." if linha["docs"][0] == "—"
                       else "Nenhum anexo encontrado.")
        if linha["novo"]:
            st.warning("Novo envio no Wix. O parecer anterior pertence à versão antiga. Revise antes de decidir.")
        opcoes = ["Decisão", "Parecer", "Arquivos", "Pontuação", "Histórico"]
        if (st.session_state.get(f"jump_{dig}") or st.session_state.get(f"abrir_docs_{dig}")):
            st.session_state[f"prontuario_{dig}"] = "Arquivos"
        aba = st.segmented_control("Prontuário", opcoes, default="Decisão", key=f"prontuario_{dig}") or "Decisão"
        if aba == "Pontuação":
            _ui.ficha(f, r["Entidade"], st.session_state["dados"], st.session_state["mapa"], selecionada=r)
            return
        if aba == "Histórico":
            st.write("Última análise", (auto or {}).get("data") or "Sem registro")
            st.write("Decisão da equipe", reg.get("doc_status", "pendente"))
            if reg.get("doc_motivo"):
                st.write(reg["doc_motivo"])
            if nuvem.ativo():
                try:
                    eventos = [e for e in nuvem.historico(200) if isinstance(e.get("detalhe"), dict)
                               and e["detalhe"].get("cnpj") == dig]
                    st.caption("Eventos deste CNPJ entre as 200 alterações mais recentes da equipe.")
                    if eventos:
                        st.dataframe([{k: e.get(k) for k in ("quando", "quem", "acao")} for e in eventos],
                                     hide_index=True, width="stretch")
                    else:
                        st.caption("Nenhum evento encontrado nesse intervalo.")
                except Exception:
                    st.warning("Histórico temporariamente indisponível.")
            return
        if aba == "Arquivos":
            _documentos(dig, r, linha, reg)
            return
        if aba == "Decisão":
            if linha["precisa"] and auto and not linha["novo"]:
                st.warning("Apenas o texto foi extraído. A análise documental ainda não está concluída.")
            doc = _calculo._docs(st.session_state["dados"]).get(dig) or {}
            motivo = doc.get("motivo")
            if doc.get("confira") and doc.get("pontos"):
                st.warning("Conferência da equipe · " + " · ".join(doc["confira"]) +
                           " As demais pendências também precisam ser resolvidas antes de aprovar.")
            if motivo:
                st.info(motivo)
            if auto:
                for chave, titulo, _ in _DOCS:
                    info = auto.get(chave) or {}
                    st.write(f"**{titulo}** · {info.get('curto') or 'Sem conclusão'}")
                    for cor, texto, *_ in info.get("linhas", []):
                        if cor != "verde":
                            st.caption(texto)
            else:
                st.info("Sem análise. Consulte os anexos em Arquivos ou acompanhe a fila de leitura.")
            docs_calc = _calculo._docs(st.session_state["dados"]) or {}
            _cartao_novo(dig, r["Entidade"], pede_receita=bool(docs_calc.get(dig, {}).get("cartao_data")))
            if linha["novo"] and reg.get("doc_status") != "aprovada":
                st.warning("Confira o novo envio em Arquivos. A aprovação anterior à releitura está bloqueada.")
            else:
                _acoes(r, reg, auto, contatos.get(dig, []), dig, doc)
            return

        teste = st.session_state.get(f"_teste_{dig}")
        if teste:
            c = st.columns([4, 1], vertical_alignment="center")
            c[0].warning("Teste com documentos de EXEMPLO (fictícios): não são desta entidade e nada foi salvo.")
            if c[1].button("Sair do teste", key=f"sairteste_{dig}", width="stretch"):
                for k in (f"_teste_{dig}", f"_arq_{dig}"):
                    st.session_state.pop(k, None)
                st.session_state.get("_pareceres", {}).pop(dig, None)
                st.rerun()
            _cartoes(teste, dig)
        elif auto:
            html_rel = _relatorio(reg, dig, r["Entidade"])
            if html_rel:
                # Lida pela IA: o próprio relatório aparece aqui (mais limpo que os cartões).
                # Todo texto da IA vai escapado e o relatório proíbe scripts (Content-Security-Policy).
                st.iframe(_relatorio(reg, dig, r["Entidade"], embutido=True), height="content",
                          alt=f"Relatório da conferência documental de {r['Entidade']}")
            else:
                _cartoes(auto, dig)  # leitura antiga: os cartões resumidos
            if html_rel:
                st.download_button("Baixar relatório da conferência", html_rel.encode("utf-8"),
                                   _nome_arquivo(r["Entidade"]), "text/html", icon=":material/description:",
                                   key=f"rel_{dig}", on_click="ignore",
                                   help="Uma página com o que a IA leu em cada documento, como separou as "
                                        "páginas e o que o sistema decidiu em cada item. Abre no navegador; "
                                        "para PDF, use Imprimir > Salvar como PDF.")
        elif linha["envio"]:
            st.info("Documentos encontrados no Wix, ainda não analisados. Use **Analisar agora** em Arquivos "
                    "(ou o botão de lote acima, para todas de uma vez).")
        else:
            st.info("Não há documentos disponíveis nesta consulta. Peça os documentos ou, se "
                    "chegaram por e-mail, suba à mão em **Enviar documentos à mão** abaixo.")



def _cartoes(auto, dig):
    if auto.get("leitura") == "ia":
        st.caption("Documentos lidos pela IA, que viu as páginas como imagem, e conferidos pelas regras do "
                   "programa." + (f" Modelo {auto.get('modelo')}." if auto.get("modelo") else "")
                   + " Confira o que estiver em Atenção, Confira visualmente ou Pendência.")
        if auto.get("observacoes"):
            with st.expander("Outras observações da leitura"):
                for o in auto["observacoes"]:
                    st.markdown(f"- {_md(o)}")
    for col, (chave, titulo, icone) in zip(st.columns(3), _DOCS):
        doc = auto.get(chave) or {}
        with col, st.container(border=True):
            st.markdown(f"**{icone} {titulo}**")
            for linha in doc.get("linhas", []):
                cor, texto = linha[0], linha[1]
                rotulo, badge = _SELO.get(cor, ("Conferir", "orange"))
                if len(linha) > 2:  # leitura pela IA: o status nas palavras da conferência
                    rotulo = linha[2]
                st.markdown(f":{badge}-badge[{_md(rotulo)}] {_md(texto)}")
            if doc.get("trecho"):
                st.caption("Trecho: “" + _md(doc["trecho"]) + "”")
            if doc.get("pagina") and doc.get("arquivo"):
                if st.button(f"Ver no documento (pág. {doc['pagina']})", key=f"pag_{chave}_{dig}",
                             icon=":material/menu_book:", type="tertiary"):
                    st.session_state[f"jump_{dig}"] = {"arquivo": doc["arquivo"], "pagina": int(doc["pagina"])}
                    st.session_state[f"abrir_docs_{dig}"] = True
                    st.rerun()


def _whatsapp_documental(dig, nome, doc):
    pontos = doc.get("pontos")
    if not pontos:
        return
    dados = st.session_state["dados"]
    inscricoes = dados[dados["cnpj"].map(so_digitos) == dig]
    if len(inscricoes) != 1:
        st.caption("Confira o cadastro antes de avisar pelo WhatsApp.")
        return
    linha = inscricoes.iloc[0]
    numero = so_digitos(str(linha.get("whatsapp") or ""))
    if len(numero) in (10, 11):
        numero = "55" + numero
    if len(numero) not in (12, 13) or not numero.startswith("55"):
        st.caption("Sem WhatsApp válido na inscrição.")
        return
    mensagem = contato.modelo_whatsapp_documentos(nome, pontos, str(linha.get("responsavel") or ""))
    if doc.get("aviso"):
        st.caption(f"Já {doc['aviso']}. Confira antes de reenviar.")
    st.link_button("Avisar pelo WhatsApp", contato.link_whatsapp(numero, mensagem),
                   icon=":material/chat:", width="stretch",
                   help=f"Abre a conversa com o número final {numero[-4:]}. Você revisa e envia.")


def _acoes(r, reg, auto, emails, dig, doc):
    if reg.get("doc_status") == "aprovada":
        c = st.columns([3, 1], vertical_alignment="center")
        c[0].success("Aprovada na documental — segue para a entrevista.")
        if c[1].button("Reabrir", key=f"reabrir_{dig}", width="stretch"):
            reg["doc_status"] = "pendente"
            _salvar_e_recarregar()
        return

    pontos = [(titulo, cor, t) for chave, titulo, _ in _DOCS
              for cor, t, *_ in ((auto or {}).get(chave) or {}).get("linhas", []) if cor != "verde"]
    b1, b2, b3 = st.columns(3)
    with b1:
        conferi = True
        if auto and pontos:
            conferi = st.checkbox("Conferi os pontos em amarelo/vermelho", key=f"conferi_{dig}")
        if st.button("Aprovar", type="primary", icon=":material/check:", key=f"aprovar_{dig}", width="stretch"):
            if not auto:
                st.warning("Analise os documentos antes de aprovar.")
            elif not conferi:
                st.warning("Marque que conferiu os pontos em amarelo/vermelho.")
            else:
                reg["doc_status"] = "aprovada"
                reg["doc_check"] = {k: True for k, _ in _TODAS}
                _salvar_e_recarregar("Aprovada. Segue para a etapa Entrevistas.")
    with b2:
        if emails:
            corpo = contato.modelo_pedir_documentos(r["Entidade"], resumo.pendencias(auto) if auto else [])
            st.link_button("Pedir documentos", contato.link_email(emails[0], "CASE 2027 — documentos", corpo),
                           icon=":material/mail:", width="stretch")
        else:
            st.caption("Sem e-mail na inscrição para pedir os documentos.")
        _whatsapp_documental(dig, r["Entidade"], doc)
    with b3:
        graves = [f"{titulo}: {t}" for titulo, cor, t in pontos if cor == "vermelho"]
        # O campo começa VAZIO: o motivo é decisão do mentor, não da leitura automática
        # (um motivo pré-escrito levou a uma exclusão errada em 05/11/2026).
        motivo = st.text_input("Motivo da exclusão", key=f"motivo_{dig}",
                               placeholder="ex.: estatuto sem finalidade esportiva")
        if graves:
            st.caption("Pontos em vermelho da leitura (confira antes): " + "; ".join(graves[:2]))
        if st.button("Excluir", icon=":material/close:", key=f"excluir_{dig}", width="stretch"):
            if not motivo.strip():
                st.warning("Informe o motivo para excluir.")
            else:
                reg["doc_status"] = "excluida"
                reg["doc_motivo"] = motivo.strip()
                st.session_state.pop("_doc_sel", None)
                st.session_state["_quadro_v"] = st.session_state.get("_quadro_v", 0) + 1
                _salvar_e_recarregar("Excluída. Ela sai do Ranking com o motivo.")


def _documentos(dig, r, linha, reg):
    """Documentos da entidade: buscar/analisar no Wix, enviar à mão, ver as
    páginas, parecer completo e leitura por IA. Os arquivos ficam só na sessão."""
    arquivos = st.session_state.get(f"_arq_{dig}")
    precisa = linha["precisa"] or (linha["envio"] and not reg.get("doc_auto"))
    from regras import liberacao
    livre = liberacao.liberada()  # leitura só depois que a Karine liberar
    trava = None if livre else "Confira a autorização em Documentos → Leitura manual."
    c = st.columns(3)
    if linha["envio"]:
        rotulo = "Analisar agora" if precisa else "Analisar de novo"
        if c[0].button(rotulo, type="primary" if precisa else "secondary", icon=":material/play_arrow:",
                       key=f"analisar_{dig}", width="stretch", disabled=not livre, help=trava):
            with st.spinner("Baixando os documentos do Wix…"):
                arquivos = wix.baixar_envio(linha["envio"])
            _analisar_e_guardar(dig, r, reg, arquivos, "wix", linha["como"], _versao(linha["envio"]))
        if not arquivos and (c[1].button("Abrir os documentos", icon=":material/folder_open:",
                                         key=f"abrir_{dig}", width="stretch")
                             or st.session_state.pop(f"abrir_docs_{dig}", False)):
            with st.spinner("Baixando os documentos do Wix…"):
                st.session_state[f"_arq_{dig}"] = wix.baixar_envio(linha["envio"])
            st.rerun()

    with st.expander("Enviar documentos à mão (recebidos por e-mail, por exemplo)"):
        manual = {}
        for (g, rot, multi), col in zip([("cartao_cnpj", "Cartão CNPJ", False), ("estatuto", "Estatuto", True),
                                         ("ata", "Ata(s)", True)], st.columns(3)):
            with col:
                up = st.file_uploader(rot, type=["pdf", "jpg", "jpeg", "png", "webp"],
                                      accept_multiple_files=multi, key=f"up_{g}_{dig}")
            lst = up if multi else ([up] if up else [])
            manual[g] = [(u.name, u.getvalue()) for u in (lst or [])]
        m = st.columns(2)
        if any(manual.values()) and m[0].button("Analisar estes arquivos", type="primary",
                                                icon=":material/play_arrow:", key=f"manual_{dig}",
                                                disabled=not livre, help=trava):
            _analisar_e_guardar(dig, r, reg, manual, "manual", "", "manual")
        if m[1].button("Testar com documentos de exemplo", icon=":material/science:", key=f"exemplo_{dig}"):
            # Só mostra: um resultado fictício NUNCA vai para o registro da entidade.
            exemplos = _carregar_exemplos()
            with st.spinner("Lendo os documentos de exemplo…"):
                p = conferencia.analisar(exemplos)
            st.session_state[f"_teste_{dig}"] = resumo.compacto(p)
            st.session_state[f"_arq_{dig}"] = exemplos
            st.session_state.setdefault("_pareceres", {})[dig] = {
                "assinatura": conferencia.assinatura(exemplos), "parecer": p}
            st.rerun()
        st.caption("Os arquivos ficam só nesta sessão (não são guardados). Fica salvo apenas o resumo da análise.")

    if not arquivos:
        return
    # "Ver no documento": consome o pedido de página ANTES de montar a pré-visualização
    # (o Streamlit não deixa alterar um widget depois de criado).
    jump = st.session_state.pop(f"jump_{dig}", None)
    if jump:
        st.session_state[f"verpdf_{dig}"] = jump["arquivo"]
        st.session_state[f"verpg_{dig}"] = int(jump["pagina"])
    _visualizar(arquivos, dig)

    guardado = st.session_state.get("_pareceres", {}).get(dig)
    p = guardado["parecer"] if guardado and guardado["assinatura"] == conferencia.assinatura(arquivos) else None
    if p is None:
        if st.button("Montar o parecer completo destes documentos", key=f"parecer_{dig}",
                     disabled=not livre, help=trava):
            with st.spinner("Lendo os documentos…"):
                p = conferencia.analisar(arquivos, dig, r["Entidade"])
            st.session_state.setdefault("_pareceres", {})[dig] = {
                "assinatura": conferencia.assinatura(arquivos), "parecer": p}
            st.rerun()
        return
    with st.expander("Parecer completo (formato oficial)"):
        _mostrar_parecer(p, dig)
    with st.expander("Leitura por IA (apoio)"):
        _leitura_ia(arquivos, dig, r["Entidade"])


def _analisar_e_guardar(dig, r, reg, arquivos, origem, como, versao):
    if not any(arquivos.values()):
        st.warning("Nenhum arquivo para analisar.")
        return
    barra = st.progress(0.0, text="Começando a leitura…")
    try:
        analise, p, aviso, info_ia = _analisar(arquivos, dig, r["Entidade"],
                                               progresso=lambda t, x: barra.progress(min(max(x, 0.0), 1.0), text=t))
    except Exception as erro:
        barra.empty()
        print(f"[documental] análise falhou ({type(erro).__name__})")
        st.error("Não consegui ler esses documentos. Pode ser um arquivo protegido por senha, "
                 "corrompido ou uma digitalização muito ruim — confira à mão.")
        return
    barra.empty()
    if not (info_ia and info_ia.get("leitura")) and (reg.get("doc_leitura") or {}).get("leitura"):
        st.warning("Só foi possível extrair o texto. A análise anterior foi preservada. Tente a leitura completa novamente.")
        return
    if not info_ia:
        aviso = "O OCR extraiu texto. Ainda falta a análise estruturada para o Ranking."
    _guardar(reg, analise, arquivos, origem, como, versao, info_ia=info_ia)
    st.session_state[f"_arq_{dig}"] = arquivos
    if p is not None:
        st.session_state.setdefault("_pareceres", {})[dig] = {"assinatura": conferencia.assinatura(arquivos),
                                                             "parecer": p}
    st.session_state["_doc_alerta"] = bool(aviso)
    _salvar_e_recarregar("Análise concluída e salva." + (f" {aviso}" if aviso else ""))


# ------------------------------------------------------------------ documentos e parecer

@st.cache_data(show_spinner=False, max_entries=40)
def _render_pagina(pdf_bytes, pagina, dpi=130):
    """Uma página do PDF como imagem PNG. Devolve (png_bytes, total_de_paginas)."""
    import io as _io
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(pdf_bytes)
    try:
        total = len(doc)
        pagina = max(1, min(pagina, total))
        img = doc[pagina - 1].render(scale=dpi / 72).to_pil()
        buf = _io.BytesIO()
        img.save(buf, "PNG")
        return buf.getvalue(), total
    finally:
        try:
            doc.close()
        except Exception:
            pass


_GIROS = {"Normal": 0, "90° direita": 90, "De cabeça para baixo": 180, "90° esquerda": 270}


def _girar(img_bytes, graus):
    """Gira a imagem no sentido horário (só para ver; o arquivo original não muda)."""
    if not graus:
        return img_bytes
    import io as _io
    from PIL import Image
    img = Image.open(_io.BytesIO(img_bytes)).rotate(-graus, expand=True)
    buf = _io.BytesIO()
    img.convert("RGB").save(buf, "PNG")
    return buf.getvalue()


def _visualizar(arquivos, dig):
    """Pré-visualização do documento escolhido (PDF página a página, ou a foto)."""
    todos = [(n, b) for lst in arquivos.values() for n, b in lst]
    if not todos:
        return
    nomes = [n for n, _ in todos]
    with st.container(horizontal=True, vertical_alignment="bottom"):
        escolha = st.selectbox("Documento", nomes, key=f"verpdf_{dig}")
        # documento enviado de lado ou de cabeça para baixo: girar só a visualização
        giro = st.segmented_control("Girar página", list(_GIROS), default="Normal",
                                    key=f"vergiro_{dig}_{escolha}") or "Normal"
    dados = next((b for n, b in todos if n == escolha), None)
    if not dados:
        return
    if escolha.lower().endswith(".docx"):
        st.download_button("Baixar documento Word", dados, escolha, key=f"word_ver_{dig}")
        return
    if texto_mod._eh_imagem(dados):
        st.image(_girar(dados, _GIROS[giro]), width="stretch")
        st.caption(escolha)
        return
    try:
        pagina = int(st.session_state.get(f"verpg_{dig}", 1))
        png, total = _render_pagina(dados, pagina)
        if total > 1:
            pagina = st.slider("Página", 1, total, min(pagina, total), key=f"verpg_{dig}")
            png, total = _render_pagina(dados, pagina)
        st.image(_girar(png, _GIROS[giro]), width="stretch")
        st.caption(f"{escolha} — página {min(pagina, total)} de {total}")
    except Exception:
        st.caption("Não consegui pré-visualizar este arquivo.")


_SEV = [(("BLOQUEANTE",), "Impede a aprovação"),
        (("PENDENCIA",), "Falta providenciar"),
        (("ATENCAO", "ATENCAO_MENOR"), "Conferir com atenção")]


def _mostrar_parecer(p, dig):
    receb = [d.get("arquivo", "") for d in p.get("documentos_recebidos", [])]
    falt = p.get("documentos_faltantes", [])
    st.caption("Recebidos: " + _md(", ".join(receb) if receb else "—")
               + "  ·  Faltando: " + _md(", ".join(falt) if falt else "nenhum"))
    if p.get("sem_texto") and not p.get("ocr_disponivel"):
        st.warning("Documento escaneado e o leitor de imagem (OCR) não está disponível aqui: "
                   + _md(", ".join(p["sem_texto"])) + ". Confira esses à mão.")
    ajustes = p.get("ajustes", [])
    for cods, titulo in _SEV:
        itens = [a for a in ajustes if a.get("status") in cods]
        if itens:
            st.markdown(f"**{titulo}**")
            for a in itens:
                st.markdown(f"- {_md(a.get('texto', ''))}")
    # O parecer oficial traz trechos dos documentos enviados pelas entidades:
    # NUNCA renderizar como HTML (unsafe_allow_html) — vira texto puro.
    texto = parecer_mod.markdown(p).replace("<br><sub>", " — ").replace("</sub>", "")
    texto = "\n".join("##" + ln if ln.startswith("#") else ln for ln in texto.split("\n"))
    st.markdown(texto)
    c1, c2 = st.columns(2)
    nome = "".join(ch for ch in p["entidade"] if ch.isalnum() or ch in " -_")[:40].strip().replace(" ", "_")
    # BOM para o Word/Bloco de Notas do Windows abrir com acentos corretos.
    c1.download_button("Baixar parecer (.md)", ("﻿" + parecer_mod.markdown(p)).encode("utf-8"),
                       f"parecer_{nome}.md", "text/markdown", key=f"dlmd_{dig}", width="stretch")
    c2.download_button("Baixar parecer (.json)",
                       json.dumps(parecer_mod.json_publico(p), ensure_ascii=False, indent=2,
                                  default=str).encode("utf-8"),
                       f"parecer_{nome}.json", "application/json", key=f"dljs_{dig}", width="stretch")


def _simnao(v):
    return "Sim" if v is True else ("Não" if v is False else "não identificado")


def _leitura_ia(arquivos, dig, nome):
    """Leitura por IA (apoio opcional). Roda só quando o mentor clica (custo)."""
    if not ia.disponivel():
        st.caption("Leitura por IA desligada — para ativar, configure a seção [ia] no Secrets.")
        return
    sig = conferencia.assinatura(arquivos)
    guardado = st.session_state.get(f"_ia_{dig}")
    atual = guardado if (guardado and guardado.get("sig") == sig) else None
    if atual is None:
        from regras import liberacao
        if st.button("Ler com IA", key=f"ia_btn_{dig}", icon=":material/smart_toy:",
                     disabled=not liberacao.liberada(),
                     help=None if liberacao.liberada() else "Leitura bloqueada até a liberação."):
            with st.spinner("A IA está lendo os documentos…"):
                res, err = ia.analisar(arquivos, nome_entidade=nome)
            st.session_state[f"_ia_{dig}"] = {"sig": sig, "res": res, "err": err}
            st.rerun()
        st.caption("A IA lê e resume o que encontrou; as regras acima continuam valendo. Você confirma.")
        return
    if atual.get("err") or not atual.get("res"):
        st.warning(atual.get("err") or "A IA não retornou resultado.")
        if st.button("Tentar de novo", key=f"ia_retry_{dig}"):
            st.session_state.pop(f"_ia_{dig}", None)
            st.rerun()
        return
    r = atual["res"]
    fin = r.get("finalidade_esportiva") or {}
    man = r.get("mandato") or {}
    reg = r.get("registro_cartorio") or {}
    st.caption(f"IA: {r.get('_provedor', '')} · {r.get('_modelo', '')}")
    if r.get("resumo"):
        st.markdown(_md(r["resumo"]))
    st.markdown(f"- Finalidade esportiva: {_simnao(fin.get('tem'))}"
                + (f" · {_md(fin.get('artigo'))}" if fin.get("artigo") else ""))
    if fin.get("trecho"):
        st.caption("Trecho: “" + _md(fin["trecho"]) + "”")
    periodo = " a ".join(x for x in [man.get("inicio"), man.get("fim")] if x)
    st.markdown(f"- Mandato vigente: {_simnao(man.get('vigente'))}" + (f" · {_md(periodo)}" if periodo else ""))
    st.markdown(f"- Registro em cartório: estatuto {_simnao(reg.get('estatuto'))} · ata {_simnao(reg.get('ata'))}")
    for pt in (r.get("pontos_atencao") or [])[:6]:
        st.markdown(f"- {_md(pt)}")
    st.caption("Leitura de apoio — confirme com os documentos. Pode errar.")
    if st.button("Reler com IA", key=f"ia_reler_{dig}"):
        st.session_state.pop(f"_ia_{dig}", None)
        st.rerun()


# ------------------------------------------------------------------ descartadas

def _mostrar_revisao(reg):
    from regras.doc_status import revisao
    rev = revisao(reg)
    if rev.get("nota"):
        st.info(rev["nota"])


def _eliminadas(eliminadas, estado, dados, f):
    from telas import resultado
    from regras import avisos, receita
    from regras.pontuacao import parse_data
    ss = st.session_state
    if ss.get("_origem_ranking") and 2 in _ui.PAGINAS and st.button("Voltar ao Ranking"):
        ss.pop("_origem_ranking", None)
        st.switch_page(_ui.PAGINAS[2])
    if eliminadas.empty:
        st.info("Nenhuma organização eliminada.")
        return
    nomes = dict(zip(eliminadas["dig"], eliminadas["Entidade"]))
    st.caption(f"{len(nomes)} eliminadas · Pesquise pelo nome para conferir a inscrição e os documentos.")
    dig = st.selectbox("Organização eliminada", sorted(nomes, key=lambda d: nomes[d].strip().casefold()),
                       format_func=nomes.get, key="elim_org")
    r = eliminadas[eliminadas["dig"] == dig].iloc[0]
    reg = estado.get(dig) or {}
    auto = _auto_atual(reg, dig) or {}
    st.warning(f"Eliminação no Ranking · {r['Motivo']}")
    _mostrar_revisao(reg)
    leitura = (reg.get("doc_leitura") or {}).get("leitura") or {}
    rotulo = resultado.DOC_ROTULO.get(r.get("Documentos"), "Sem análise")
    if not leitura and auto:
        rotulo = "Somente leitura automática (OCR)"
    st.markdown(f"**Documentos · {rotulo}**")
    if r.get("Docs motivo"):
        st.write(r["Docs motivo"])
    consulta = receita.carregar_todas().get(dig) or {}
    abertura = parse_data(consulta.get("data_abertura") or "")
    declarada = parse_data(r.get("_data_fundacao") or "")
    if abertura and declarada and abertura != declarada:
        st.info(f"Data informada na inscrição {declarada:%d/%m/%Y} · "
                f"Abertura no cadastro do CNPJ {abertura:%d/%m/%Y}.")
    if consulta:
        with st.expander("Consulta do CNPJ"):
            st.caption(receita.resumo(consulta))
            st.download_button("Baixar comprovante da consulta", receita.comprovante_pdf(dig, consulta, nomes[dig]),
                               "consulta_cnpj.pdf", "application/pdf", on_click="ignore")
    if r.get("Documentos") == "APTO" and "19. Sem 2h" in str(r["Motivo"]):
        from telas import _aviso
        with st.expander("Confirmar disponibilidade para a mentoria"):
            linha = dados[dados["cnpj"].map(so_digitos) == dig].iloc[-1].to_dict()
            nome = nomes[dig].strip()
            msg = (f"Olá, equipe do {nome}! Na inscrição do CASE 2027 consta que a organização não dispõe de "
                   "duas horas semanais para a mentoria. Podem confirmar se essa informação está correta ou "
                   "se houve engano no preenchimento? Obrigada, equipe CASE.")
            _aviso.caixa_email(f"disp_{dig}", linha, "CASE 2027 · Disponibilidade para mentoria",
                               msg, avisos.carregar("disponibilidade").get(dig),
                               lambda aviso: avisos.marcar("disponibilidade", dig, aviso), whatsapp=msg)
    if auto:
        _cartoes(auto, dig)
    else:
        st.info("Ainda não há análise salva.")
    chave = "_elim_arquivos"
    if st.button("Abrir documentos originais") or ss.pop(f"abrir_docs_{dig}", False):
        ss.pop(chave, None)
        try:
            ss[chave] = (dig, resultado._baixar_documentos(dados, f, dig) or {})
        except Exception:
            st.warning("Não foi possível acessar os documentos no Wix agora.")
    if ss.get(chave, (None,))[0] == dig:
        arquivos = ss[chave][1]
        if not any(arquivos.values()):
            st.info("Nenhum arquivo disponível no Wix.")
            return
        salto = ss.pop(f"jump_{dig}", None)
        if salto:
            ss[f"verpdf_{dig}"] = salto["arquivo"]
            ss[f"verpg_{dig}"] = int(salto["pagina"])
        _visualizar(arquivos, dig)


def _banco_descartadas(f):
    desc = funil.descartadas(f)
    with st.expander(f"Banco de descartadas ({len(desc)})"):
        if len(desc) == 0:
            st.caption("Nenhuma organização descartada até aqui.")
            return
        st.caption("Organizações que saíram do processo, com o motivo. Você pode restaurar se foi engano.")
        st.dataframe(
            desc[["Posição", "Entidade", "Cidade", "UF", "Nota", "Fase", "Motivo"]],
            width="stretch", hide_index=True,
            column_config={"Nota": st.column_config.NumberColumn("Nota"),
                           "Fase": st.column_config.TextColumn("Excluída em")},
        )
        rotulos = {f"{r.Entidade} · {r.Motivo}": r.dig for r in desc.itertuples()}
        alvo = st.selectbox("Restaurar organização", ["—"] + list(rotulos.keys()), key="restaurar_sel")
        if alvo != "—" and st.button("Restaurar para o processo"):
            reg = proc.registro(_calculo.estado(), rotulos[alvo])
            reg["doc_status"] = "pendente"
            reg["doc_motivo"] = ""
            reg["entrevista_status"] = "pendente"
            reg["entrevista_motivo"] = ""
            _calculo.salvar_estado()
            st.rerun()
