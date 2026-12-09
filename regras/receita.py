# -*- coding: utf-8 -*-
"""
Consulta do CNPJ na Receita (consulta pública: BrasilAPI, reserva cnpj.ws) guardada no banco.

Pedido da Karine (08/12/2026): quem mandou o cartão CNPJ emitido em outro dia não precisa
reenviar — a consulta feita depois da inscrição, mostrando ATIVA e associação, vale como
o cartão do dia (leitura/regras_ia.py, _cartao). Só o número do CNPJ sai do sistema.

Banco: "receita/<cnpj>" -> {"quando": "dd/mm/aaaa", "situacao", "natureza_codigo", "natureza",
"data_abertura", "razao_social"}.
"""
import datetime as dt
import json
import time

from regras import nuvem

PREFIXO = "receita/"
_cache = {"em": 0.0, "dados": None}


def carregar_todas():
    """{cnpj: consulta} (guardado 60 s na memória)."""
    if _cache["dados"] is not None and time.time() - _cache["em"] < 60:
        return _cache["dados"]
    dados = {}
    try:
        if nuvem.ativo():
            for chave, txt in nuvem.ler_prefixo(PREFIXO).items():
                try:
                    dados[chave[len(PREFIXO):]] = json.loads(txt)
                except Exception:
                    continue
    except Exception:
        dados = _cache["dados"] or {}
    _cache.update(em=time.time(), dados=dados)
    return dados


def consultar(cnpjs, quem=""):
    """Consulta na Receita e grava. Devolve {cnpj: consulta ou None (não respondeu)}."""
    from leitura import cnpj_online
    hoje = dt.date.today().strftime("%d/%m/%Y")
    saida, gravar = {}, {}
    for c in cnpjs:
        r = cnpj_online.consultar(c)
        if not r:
            saida[c] = None
            continue
        d = {"quando": hoje, "situacao": r.get("situacao"), "natureza_codigo": r.get("natureza_codigo"),
             "natureza": r.get("natureza"), "data_abertura": r.get("data_abertura"),
             "razao_social": r.get("razao_social"), "municipio": r.get("municipio"), "uf": r.get("uf"),
             "fonte": r.get("fonte") or "consulta pública"}
        saida[c] = d
        gravar[PREFIXO + c] = json.dumps(d, ensure_ascii=False)
    if gravar and nuvem.ativo():
        nuvem.gravar(gravar)
        nuvem.registrar("consulta_receita", {"consultados": len(gravar), "sem_resposta": len(cnpjs) - len(gravar)})
        _cache["dados"] = None
    return saida


def _br(iso):
    """'2010-02-01' -> '01/02/2010' (já em dd/mm/aaaa fica como está)."""
    t = str(iso or "")
    return f"{t[8:10]}/{t[5:7]}/{t[:4]}" if len(t) >= 10 and t[4] == "-" else (t or "—")


def resumo(consulta):
    """Uma linha para a tela: 'Cartão novo tirado na Receita em 08/12/2026: ATIVA · Associação Privada'."""
    if not consulta:
        return ""
    return (f"Cartão novo tirado na Receita em {consulta.get('quando')}: {consulta.get('situacao') or '—'}"
            f" · {consulta.get('natureza') or consulta.get('natureza_codigo') or '—'}"
            f" · aberta em {_br(consulta.get('data_abertura'))}")


def comprovante_pdf(cnpj, consulta, nome=""):
    """PDF de uma página com a consulta guardada (o "cartão novo"), para ver e arquivar."""
    import os
    from fpdf import FPDF
    from regras.relatorio_pdf import _FONTES
    d = "".join(c for c in str(cnpj) if c.isdigit())
    cnpj_fmt = f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}" if len(d) == 14 else str(cnpj)
    pdf = FPDF(format="A4")
    pdf.add_font("dj", "", os.path.join(_FONTES, "DejaVuSans.ttf"))
    pdf.add_font("dj", "B", os.path.join(_FONTES, "DejaVuSans-Bold.ttf"))
    pdf.add_page()
    pdf.set_margins(20, 20, 20)
    pdf.set_font("dj", "B", 15)
    pdf.cell(0, 10, "Comprovante de consulta do CNPJ", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("dj", "", 9)
    pdf.multi_cell(0, 5, "CASE 2027 · consulta pública dos dados da Receita Federal, feita pelo sistema. "
                         "Vale no lugar do cartão CNPJ emitido em outra data (o original enviado continua "
                         "guardado na inscrição).", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    linhas = [("Organização (inscrição)", nome or "—"), ("Razão social na Receita", consulta.get("razao_social")),
              ("CNPJ", cnpj_fmt), ("Situação cadastral", consulta.get("situacao")),
              ("Natureza jurídica", " ".join(x for x in [consulta.get("natureza_codigo"),
                                                         consulta.get("natureza")] if x)),
              ("Data de abertura", _br(consulta.get("data_abertura"))),
              ("Município/UF", "/".join(x for x in [consulta.get("municipio"), consulta.get("uf")] if x)),
              ("Consulta feita em", consulta.get("quando")), ("Fonte", consulta.get("fonte") or "consulta pública")]
    for rot, val in linhas:
        pdf.set_font("dj", "B", 10)
        pdf.cell(55, 8, rot)
        pdf.set_font("dj", "", 10)
        pdf.multi_cell(0, 8, str(val or "—"), new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())
