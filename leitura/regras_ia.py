# -*- coding: utf-8 -*-
"""
Regras da conferência documental aplicadas à leitura da IA (leitura/leitor_ia.py).

A IA só LÊ; aqui o sistema DECIDE, sempre do mesmo jeito. Cada item sai com:
status (OK / Atenção / Confira visualmente / Pendência / Não apto), o motivo em
uma linha e a evidência (arquivo, página, artigo, trecho).

Regras combinadas com a Karine (06/11/2026):
- Cartão: situação diferente de ATIVA, natureza de empresa (2xx, Ltda, MEI,
  empresário) ou abertura depois de 01/03/2026 = NÃO APTO. Emissão em data
  diferente da inscrição = Atenção. O resto é atenção, nunca exclusão.
- Finalidade: esporte no artigo de finalidades (inclui "Das Atividades") = OK;
  em outro lugar (meios, prerrogativas, caráter) = Atenção; nenhum = Pendência.
  Karine (10/12/2026): esporte em NENHUM lugar do estatuto = ELIMINADA (mudar o estatuto
  é inviável; sem aviso). Esporte só fora das finalidades continua Não apto/pendente.
  Falha na numeração dos artigos = só detalhe (Karine, 10/12/2026: erro comum dos
  cartórios; não tira a aptidão nem entra no aviso à organização).
- Mandato: qualquer ata que eleja/empossa (inclusive a de fundação) serve se o
  mandato estiver vigente na data da INSCRIÇÃO. Ordem: período escrito na ata;
  senão data da assembleia + duração (ata ou estatuto). Vencido = Pendência
  (Atenção se houver prorrogação prevista). Ata x estatuto divergentes = Atenção.
  Karine (10/12/2026): estatuto reformulado DEPOIS da ata -> a duração da ata seguiu o
  estatuto da época (não é divergência). Mandato vigente na inscrição mas já terminado
  hoje = Atenção: pedir a ata da eleição da nova diretoria, registrada.
- Cartório: só vale registro/averbação em Registro Civil de Pessoas Jurídicas.
  "Só protocolado" ou sem registro = Pendência. Carimbo que existe mas não dá
  para ler = Confira visualmente (nunca Pendência). Karine (16/12/2026): registro
  encontrado com dígito/selo pouco nítido e cidade do cartório diferente da sede
  (comarca vizinha) = detalhe, não tiram a aptidão.
"""
import datetime as dt
import re
import unicodedata

OK, ATENCAO, CONFIRA, PENDENCIA, NAO_APTO = "OK", "ATENCAO", "CONFIRA", "PENDENCIA", "NAO_APTO"
ROTULO = {OK: "OK", ATENCAO: "Atenção", CONFIRA: "Confira visualmente",
          PENDENCIA: "Pendência", NAO_APTO: "Não apto"}
_PESO = {OK: 0, ATENCAO: 1, CONFIRA: 2, PENDENCIA: 3, NAO_APTO: 4}
CORTE_ABERTURA = dt.date(2026, 3, 1)
BLOCOS = ("documentos", "cartao", "finalidade", "mandato", "cartorio")


# ------------------------------------------------------------------ apoio

def _sem_acento(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip().lower()


def _digitos(t):
    return re.sub(r"\D", "", str(t or ""))


def data(txt, fim_do_mes=False):
    """'dd/mm/aaaa' ou 'mm/aaaa' -> date. mm/aaaa vira dia 1 (ou o último dia)."""
    s = str(txt or "")
    m = re.fullmatch(r"\s*(\d{4})-(\d{2})-(\d{2}).*", s)  # aaaa-mm-dd (consulta na Receita)
    if m:
        try:
            return dt.date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        try:
            return dt.date(int(m[3]), int(m[2]), int(m[1]))
        except ValueError:
            return None
    m = re.search(r"(?<!\d)(\d{1,2})/(\d{4})", s)
    if m:
        a, mes = int(m[2]), int(m[1])
        if not 1 <= mes <= 12:
            return None
        if not fim_do_mes:
            return dt.date(a, mes, 1)
        prox = dt.date(a + (mes == 12), mes % 12 + 1, 1)
        return prox - dt.timedelta(days=1)
    return None


def _somar_anos(d, anos):
    meses = int(round(float(anos) * 12))
    a, m = divmod(d.month - 1 + meses, 12)
    ano, mes = d.year + a, m + 1
    try:
        alvo = dt.date(ano, mes, d.day)
    except ValueError:
        alvo = dt.date(ano, mes, 28)
    return alvo - dt.timedelta(days=1)


def _br(d):
    return d.strftime("%d/%m/%Y") if d else "?"


def _ev(arquivo=None, pagina=None, artigo=None, trecho=None):
    return {"arquivo": arquivo, "pagina": pagina, "artigo": artigo, "trecho": trecho}


def _item(bloco, item, status, motivo, ev=None, elimina=False):
    """`elimina`: tira a organização da seleção (não há o que pedir para corrigir)."""
    return {"bloco": bloco, "item": item, "status": status, "rotulo": ROTULO[status],
            "motivo": motivo, "evidencia": ev or _ev(), "elimina": elimina}


def _cidade(t):
    """Só o nome da cidade, sem UF/acento ('Serra/ES' -> 'serra')."""
    s = _sem_acento(t)
    s = re.split(r"[/\-,(]| - ", s)[0]
    return s.strip()


# ------------------------------------------------------------------ blocos

def _documentos(L, insc):
    itens = []
    ent = L.get("entidade") or {}
    cart = L.get("cartao") or {}
    cnpj_doc = _digitos(cart.get("cnpj") or ent.get("cnpj"))
    cnpj_insc = _digitos(insc.get("cnpj"))
    if cnpj_doc and len(cnpj_insc) == 14 and cnpj_doc != cnpj_insc:
        itens.append(_item("documentos", "Entidade dos documentos", PENDENCIA,
                           "Os documentos são de outro CNPJ — não são da entidade inscrita.",
                           _ev(cart.get("arquivo"), cart.get("pagina"), trecho=cart.get("nome_empresarial"))))
    elif ent.get("todos_os_documentos_sao_da_mesma_entidade") is False:
        itens.append(_item("documentos", "Entidade dos documentos", ATENCAO,
                           "Nem todos os documentos parecem ser da mesma entidade. "
                           + (ent.get("observacao") or "")))
    campo = {"cartao_cnpj": "Cartão CNPJ", "estatuto": "Estatuto", "ata": "Ata"}
    # (22/12/2026) a triagem olha só o texto embutido; se a leitura pelas imagens usou o arquivo,
    # ele é o documento certo e não se pede outro.
    lidos = {str(b.get("arquivo") or "").strip().lower()
             for b in [L.get("cartao"), L.get("estatuto"), *(L.get("atas") or []),
                       *(L.get("outros_estatutos") or [])] if isinstance(b, dict)} - {""}
    for t in L.get("_triagem") or []:
        if not t.get("passa") and str(t.get("nome") or "").strip().lower() not in lidos:
            itens.append(_item("documentos", f"Arquivo fora do padrão ({campo.get(t.get('grupo'), t.get('grupo'))})",
                               PENDENCIA, f"{t.get('nome')}: {t.get('motivo')}. Não foi lido — peça o documento "
                               "certo.", _ev(t.get("nome"), 1)))
    if L.get("_fora"):
        itens.append(_item("documentos", "Arquivos que não abriram", PENDENCIA,
                           "Não foi possível ler: " + ", ".join(L["_fora"])
                           + " (formato não aceito, como Word ou Excel, ou arquivo corrompido) — peça em PDF."))
    return itens


def _cartao(L, insc):
    c = L.get("cartao")
    if not c:
        # Karine (21/12/2026): sem o cartão, a consulta na Receita depois da inscrição vale no lugar dele
        # (ATIVA, associação e aberta até o corte), como já vale para o cartão de outra data.
        rf = insc.get("receita") or {}
        rf_dia, di = data(rf.get("quando")), insc.get("data_inscricao")
        ab = data(rf.get("data_abertura"))
        if (str(rf.get("situacao", "")).upper().startswith("ATIVA") and rf_dia and di and rf_dia >= di
                and str(rf.get("natureza_codigo") or "").strip()
                and not str(rf.get("natureza_codigo")).startswith("2")
                and not (ab and ab > CORTE_ABERTURA)):
            return [_item("cartao", "Cartão CNPJ", OK,
                          f"Cartão não enviado; CNPJ consultado na Receita em {_br(rf_dia)}: ATIVA "
                          f"({rf.get('natureza') or 'associação'}). A consulta vale como o cartão.")]
        return [_item("cartao", "Cartão CNPJ", NAO_APTO, "Cartão CNPJ não encontrado entre os documentos "
                      "(um Quadro de Sócios ou uma consulta do TCU não substituem o cartão). A consulta na "
                      "Receita pode valer no lugar dele.")]
    ev = _ev(c.get("arquivo"), c.get("pagina"))
    itens = []
    sit = _sem_acento(c.get("situacao_cadastral"))
    if not sit:
        itens.append(_item("cartao", "Situação cadastral", CONFIRA, "Não deu para ler a situação cadastral.", ev))
    elif sit.startswith("ativa"):
        itens.append(_item("cartao", "Situação cadastral", OK, "ATIVA.", ev))
    else:
        itens.append(_item("cartao", "Situação cadastral", NAO_APTO,
                           f"Situação {c.get('situacao_cadastral')} — só ATIVA pode participar.", ev))

    cod = _digitos(c.get("natureza_codigo"))
    nome = _sem_acento(c.get("nome_empresarial"))
    desc = _sem_acento(c.get("natureza_descricao"))
    empresa = (cod.startswith("2") or re.search(r"\bltda\b|\beireli\b|\bmei\b", nome)
               or re.search(r"empresari|microempreendedor|sociedade empresaria|limitada", desc))
    nat = f"{c.get('natureza_codigo') or ''} {c.get('natureza_descricao') or ''}".strip()
    if empresa:
        itens.append(_item("cartao", "Natureza jurídica", NAO_APTO,
                           f"Natureza de empresa ({nat or 'Ltda/MEI'}) — só OSC pode participar.", ev))
    elif cod.startswith("3"):
        itens.append(_item("cartao", "Natureza jurídica", OK, f"{nat} (sem fins lucrativos).", ev))
    elif cod:
        itens.append(_item("cartao", "Natureza jurídica", ATENCAO, f"{nat} — confira se pode participar.", ev))
    else:
        itens.append(_item("cartao", "Natureza jurídica", CONFIRA, "Não deu para ler a natureza jurídica.", ev))

    ab = data(c.get("data_abertura"))
    # Karine (28/12/2026): abertura ilegível no cartão -> vale a data da consulta na Receita.
    ab_rf = data((insc.get("receita") or {}).get("data_abertura"))
    if not ab and ab_rf:
        if ab_rf > CORTE_ABERTURA:
            itens.append(_item("cartao", "Data de abertura", NAO_APTO,
                               f"Aberta em {_br(ab_rf)} (consulta na Receita), depois de {_br(CORTE_ABERTURA)} "
                               "— não terá 1 ano de funcionamento.", ev))
        else:
            itens.append(_item("cartao", "Data de abertura", OK,
                               f"Data ilegível no cartão. Aberta em {_br(ab_rf)} (consulta na Receita).", ev))
    elif not ab:
        itens.append(_item("cartao", "Data de abertura", CONFIRA, "Não deu para ler a data de abertura.", ev))
    elif ab > CORTE_ABERTURA:
        itens.append(_item("cartao", "Data de abertura", NAO_APTO,
                           f"Aberta em {_br(ab)}, depois de {_br(CORTE_ABERTURA)} — não terá 1 ano de "
                           "funcionamento.", ev))
    else:
        itens.append(_item("cartao", "Data de abertura", OK, f"Aberta em {_br(ab)}.", ev))

    em = data(c.get("data_emissao"))
    di = insc.get("data_inscricao")
    rf = insc.get("receita") or {}
    rf_dia = data(rf.get("quando"))
    # Karine (08/12/2026): cartão emitido em outro dia, mas a consulta de hoje na Receita confirma
    # ATIVA e associação -> vale como o cartão do dia (a organização não precisa reenviar).
    receita_ok = (str(rf.get("situacao", "")).upper().startswith("ATIVA") and rf_dia and di and rf_dia >= di
                  and not str(rf.get("natureza_codigo", "")).startswith("2"))
    if not em and receita_ok and str(rf.get("natureza_codigo") or "").strip():
        itens.append(_item("cartao", "Data de emissão", OK,
                           f"Data ilegível no cartão. CNPJ confirmado na Receita em {_br(rf_dia)} (ATIVA).", ev))
    elif em and di and em != di and receita_ok:
        itens.append(_item("cartao", "Data de emissão", OK,
                           f"Cartão de {_br(em)}; confirmado na Receita em {_br(rf_dia)}: ATIVA "
                           f"({rf.get('natureza') or 'associação'}).", ev))
    elif em and di:
        st = OK if em == di else ATENCAO
        itens.append(_item("cartao", "Data de emissão", st,
                           f"Emitido em {_br(em)}" + ("" if st == OK else
                                                      f", inscrição em {_br(di)} — o cartão precisa ser do dia da inscrição.")
                           + ("." if st == OK else ""), ev))
    elif not em:
        itens.append(_item("cartao", "Data de emissão", CONFIRA, "Não deu para ler a data de emissão.", ev))

    cnpj_doc, cnpj_insc = _digitos(c.get("cnpj")), _digitos(insc.get("cnpj"))
    if cnpj_doc and cnpj_insc and len(cnpj_insc) != 14:
        itens.append(_item("cartao", "CNPJ da inscrição", ATENCAO,
                           "O CNPJ foi digitado errado na inscrição; vale o do cartão.", ev))
    return itens


def _finalidade(L):
    e = L.get("estatuto")
    if not e:
        return [_item("finalidade", "Estatuto", NAO_APTO, "Estatuto não encontrado entre os documentos.")]
    f = e.get("finalidade") or {}
    ev = _ev(e.get("arquivo"), f.get("pagina"), f.get("artigo"), f.get("trecho"))
    local = f.get("local")
    onde = " · ".join(x for x in [f.get("artigo"), f.get("titulo_secao")] if x)
    if local == "artigo_de_finalidades":
        itens = [_item("finalidade", "Finalidade esportiva", OK, f"Esporte no artigo de finalidades ({onde}).", ev)]
    elif local in ("outro_artigo", "meios_ou_atividades", "prerrogativas", "natureza_ou_carater"):
        lugar = {"outro_artigo": "em outro artigo", "meios_ou_atividades": "só entre os meios/atividades",
                 "prerrogativas": "só entre as prerrogativas", "natureza_ou_carater": "só no caráter/nome"}[local]
        itens = [_item("finalidade", "Finalidade esportiva", NAO_APTO,
                       f"Esporte aparece {lugar} ({onde}), fora do artigo de finalidades — o esporte "
                       "precisa estar entre as finalidades do estatuto.", ev)]
    else:
        itens = [_item("finalidade", "Finalidade esportiva", NAO_APTO,
                       "Não há finalidade esportiva no estatuto.", ev, elimina=True)]
    num = e.get("numeracao_artigos") or {}
    falhas = num.get("falhas") or []
    if num.get("sequencia_ok") is False:
        txt = "; ".join(f"{x.get('descricao')} (p.{x.get('pagina')})" for x in falhas[:4]) or "falha na numeração"
        # detalhe: fica registrado para a equipe, mas não conta na aptidão nem vai no aviso
        itens.append(_item("finalidade", "Numeração dos artigos", OK, f"Detalhe, não afeta a aptidão: {txt}",
                           _ev(e.get("arquivo"), (falhas[0].get("pagina") if falhas else None))))
    return itens


def _ata_da_diretoria(L):
    """A ata mais recente que elege/empossa a diretoria (inclui fundação)."""
    atas = [a for a in (L.get("atas") or []) if a.get("elege_ou_empossa_diretoria")
            or a.get("tipo") in ("eleicao_e_posse", "eleicao", "posse", "fundacao")]
    return max(atas, key=lambda a: data(a.get("data_assembleia")) or dt.date(1900, 1, 1)) if atas else None


def _data_do_estatuto(e):
    """Data do estatuto atual: a do texto ou, sem ela, a do registro em cartório."""
    return data(e.get("data_do_estatuto")) or data((e.get("registro") or {}).get("data_registro"))


def _mandato(L, insc):
    ref = insc.get("data_inscricao") or dt.date.today()
    hoje = insc.get("hoje") or dt.date.today()
    a = _ata_da_diretoria(L)
    e = L.get("estatuto") or {}
    me = e.get("mandato_diretoria") or {}
    if not a:
        return [_item("mandato", "Ata da diretoria", NAO_APTO,
                      "Nenhuma ata que eleja ou empossa a diretoria foi encontrada.")]
    ev = _ev(a.get("arquivo"), a.get("pagina_periodo"), trecho=a.get("periodo_trecho"))
    assembleia = data(a.get("data_assembleia"))
    inicio = data(a.get("inicio_mandato")) or assembleia
    fim = data(a.get("fim_mandato"), fim_do_mes=True)
    como = "período escrito na ata"
    dur = a.get("duracao_anos") or me.get("duracao_anos")
    if not fim and inicio and dur:
        fim = _somar_anos(inicio, dur)
        como = ("início + duração escrita na ata" if a.get("duracao_anos")
                else f"início + duração do estatuto ({me.get('artigo') or 'estatuto'})")
    itens = []
    if not fim:
        itens.append(_item("mandato", "Mandato vigente", ATENCAO,
                           "Não foi possível saber até quando vai o mandato — confira a ata e o estatuto.", ev))
    elif fim >= ref and fim < hoje:
        # vigente na inscrição (vale para a seleção), mas a diretoria de agora é outra
        itens.append(_item("mandato", "Mandato vigente", ATENCAO,
                           f"Na inscrição o mandato estava vigente ({_br(inicio)} a {_br(fim)}), mas terminou "
                           f"em {_br(fim)} — envie a ata da eleição da nova diretoria, registrada em cartório.",
                           ev))
    elif fim >= ref:
        itens.append(_item("mandato", "Mandato vigente", OK,
                           f"Vigente: {_br(inicio)} a {_br(fim)} ({como}).", ev))
    elif a.get("prorrogacao_trecho") or me.get("prorrogacao_trecho"):
        itens.append(_item("mandato", "Mandato vigente", NAO_APTO,
                           f"Mandato vencido em {_br(fim)}. O estatuto/ata prevê prorrogação — só vale com ata "
                           "registrada que prorrogue ou da nova diretoria.", ev))
    else:
        itens.append(_item("mandato", "Mandato vigente", NAO_APTO,
                           f"Mandato vencido em {_br(fim)} — falta a ata da diretoria atual, registrada.", ev))
    data_est = _data_do_estatuto(e)
    if a.get("duracao_anos") and me.get("duracao_anos") and \
            abs(float(a["duracao_anos"]) - float(me["duracao_anos"])) > 0.01 and \
            assembleia and data_est and data_est > assembleia:
        # estatuto reformulado depois da eleição: a ata seguiu o estatuto da época
        itens.append(_item("mandato", "Ata x estatuto", OK,
                           f"A ata ({_br(assembleia)}) é de antes do estatuto atual ({_br(data_est)}): os "
                           f"{a['duracao_anos']:g} anos seguiram o estatuto da época; o atual prevê "
                           f"{me['duracao_anos']:g} anos ({me.get('artigo') or 'estatuto'}).",
                           _ev(e.get("arquivo"), me.get("pagina"), me.get("artigo"), me.get("trecho"))))
    elif a.get("duracao_anos") and me.get("duracao_anos") and \
            abs(float(a["duracao_anos"]) - float(me["duracao_anos"])) > 0.01:
        itens.append(_item("mandato", "Ata x estatuto", ATENCAO,
                           f"A ata fala em {a['duracao_anos']:g} anos e o estatuto em "
                           f"{me['duracao_anos']:g} anos ({me.get('artigo') or ''}).",
                           _ev(e.get("arquivo"), me.get("pagina"), me.get("artigo"), me.get("trecho"))))
    if a.get("tipo") == "fundacao":
        itens.append(_item("mandato", "Tipo de ata", OK, "Ata de fundação vale porque o mandato está vigente."
                           if fim and fim >= ref else "Ata de fundação.", ev))
    return itens


def _registro(peca, reg, sede, bloco="cartorio"):
    reg = reg or {}
    de = {"estatuto": "do estatuto", "ata": "da ata"}.get(peca, f"do {peca}")
    sit = reg.get("situacao")
    ev = _ev(reg.get("arquivo"), reg.get("pagina"), trecho=reg.get("trecho"))
    dados = ", ".join(x for x in [
        reg.get("cartorio_nome"), (f"registro {reg['numero_registro']}" if reg.get("numero_registro") else None),
        reg.get("averbacao"), (f"livro {reg['livro']}" if reg.get("livro") else None),
        (f"fls. {reg['folha']}" if reg.get("folha") else None), reg.get("data_registro")] if x)
    itens = []
    if sit == "registrado":
        if reg.get("e_registro_civil_pessoas_juridicas") is False:
            itens.append(_item(bloco, f"Registro {de}", ATENCAO,
                               f"Registrado, mas não em Pessoas Jurídicas ({reg.get('cartorio_nome') or '?'}).", ev))
        else:
            itens.append(_item(bloco, f"Registro {de}", OK, f"Registrado: {dados}.", ev))
        if reg.get("incertezas"):
            # Karine (16/12/2026): o registro existe; dígito/selo pouco nítido é detalhe, não tira a aptidão
            itens.append(_item(bloco, f"Números do registro {de}", OK,
                               f"Detalhe, não afeta a aptidão: no carimbo "
                               f"({reg.get('posicao_na_pagina') or 'página indicada'}), {reg['incertezas']}", ev))
    elif sit == "a_conferir":
        itens.append(_item(bloco, f"Registro {de}", CONFIRA,
                           "Confirmar o registro no original. " + (reg.get("posicao_na_pagina") or ""), ev))
    elif sit == "ilegivel":
        itens.append(_item(bloco, f"Registro {de}", CONFIRA,
                           f"Há carimbo de cartório, mas não dá para ler "
                           f"({reg.get('posicao_na_pagina') or 'página indicada'}).", ev))
    elif sit == "so_protocolado":
        itens.append(_item(bloco, f"Registro {de}", NAO_APTO,
                           "Só protocolado no cartório, sem registro — precisa estar registrado.", ev))
    else:
        itens.append(_item(bloco, f"Registro {de}", NAO_APTO,
                           f"Sem registro em cartório ({peca} enviado) — precisa estar registrado.", ev))
    cid = _cidade(reg.get("cidade_cartorio"))
    if sit == "registrado" and cid and sede and cid != _cidade(sede):
        # Karine (16/12/2026): quase sempre é o cartório da comarca vizinha — detalhe, não tira a aptidão
        itens.append(_item(bloco, f"Cidade do cartório ({peca})", OK,
                           f"Detalhe, não afeta a aptidão: cartório em {reg.get('cidade_cartorio')}, sede em {sede}.",
                           ev))
    return itens


def _cartorio(L, insc):
    sede = insc.get("cidade_uf") or (L.get("cartao") or {}).get("municipio_uf") \
        or (L.get("entidade") or {}).get("cidade_uf_sede")
    itens = []
    if L.get("estatuto"):
        itens += _registro("estatuto", L["estatuto"].get("registro"), sede)
    a = _ata_da_diretoria(L)
    if a:
        itens += _registro("ata", a.get("registro"), sede)
    return itens


# ------------------------------------------------------------------ entrada

def avaliar(leitura, cnpj=None, data_inscricao=None, cidade_uf=None, receita=None, hoje=None):
    """leitura: o dict do leitor_ia. receita: consulta do CNPJ na Receita (regras/receita.py), se houver.
    Devolve {itens, blocos, resultado}."""
    insc = {"cnpj": cnpj, "data_inscricao": data_inscricao if isinstance(data_inscricao, dt.date)
            else data(data_inscricao), "cidade_uf": cidade_uf, "receita": receita, "hoje": hoje}
    itens = (_documentos(leitura, insc) + _cartao(leitura, insc) + _finalidade(leitura)
             + _mandato(leitura, insc) + _cartorio(leitura, insc))
    blocos = {}
    for b in BLOCOS:
        sts = [i["status"] for i in itens if i["bloco"] == b]
        if sts:
            blocos[b] = max(sts, key=_PESO.get)
    pior = max((i["status"] for i in itens), key=_PESO.get, default=OK)
    # Decisão da Karine (08/12/2026): sem cartão CNPJ, sem esporte nas finalidades do estatuto,
    # mandato vencido, estatuto/ata sem registro em cartório ou sem ata da diretoria = NÃO APTO.
    # (21/12/2026) cartão não enviado, mas a consulta na Receita valeu no lugar dele: não falta
    cartao_pela_receita = any(i["item"] == "Cartão CNPJ" and i["status"] == OK for i in itens)
    faltam = [nome for nome, falta in (("cartão CNPJ", not leitura.get("cartao") and not cartao_pela_receita),
                                       ("estatuto", not leitura.get("estatuto")),
                                       ("ata da diretoria", not _ata_da_diretoria(leitura))) if falta]
    if pior == NAO_APTO or faltam:
        resultado = "NAO_APTO"
    else:
        resultado = "APTO" if pior == OK else "APTO_COM_AJUSTES"
    return {"itens": itens, "blocos": blocos, "resultado": resultado, "faltam": faltam,
            "elimina": [i for i in itens if i.get("elimina")]}
