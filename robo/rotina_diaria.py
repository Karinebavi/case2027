# -*- coding: utf-8 -*-
"""
Rotina diária do CASE 2027 rodando no GitHub (.github/workflows/rotina-diaria.yml).
Antes rodava inteira no computador da Karine; agora lá fica só a leitura dos documentos.

  python robo/rotina_diaria.py preparar  -> busca as inscrições do Wix e grava a fila de leitura
                                            ("rotina/fila"), que o computador da Karine lê
  python robo/rotina_diaria.py fechar    -> consulta na Receita os cartões CNPJ de outra data,
                                            confere a LIE e grava o resumo do dia
                                            ("rotina/resumo/AAAA-MM-DD"), que aparece na tela
                                            "Rotina diária"

Não usa IA e não abre documentos. O registro do GitHub é PÚBLICO: aqui só se imprime
contagem, nunca nome, CNPJ ou e-mail (os nomes ficam só no banco).

Secrets do GitHub: WIX_API_KEY, WIX_SITE_ID, WIX_FORM_ID, WIX_FORM_DOCS, SUPABASE_URL, SUPABASE_KEY.
"""
import collections
import os
import sys

os.environ["CASE_ROBO"] = "1"
os.environ.setdefault("CASE_QUEM", "Rotina diária (robô do sistema)")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from regras import rotina  # noqa: E402


def _quadro():
    """Base pontuada + resultado dos documentos de cada inscrita."""
    from regras import base_dados, doc_status, normalizacao, pontuacao, processo, receita
    from regras.memoria import so_digitos
    dados = base_dados.carregar()
    if hasattr(base_dados, "para_telas"):  # esconde inscrições de teste (CNPJ 000...)
        dados = base_dados.para_telas(dados)
    s = pontuacao.calcular(dados, normalizacao.mapa_identidade())
    s["dig"] = s["CNPJ"].map(so_digitos)
    s["data_envio"] = dados.loc[s.index, "data_envio"].values
    est = processo.carregar()
    docs = doc_status.resultados(est, dados, receita=receita.carregar_todas())
    return dados, s, est, docs


def _fila(dados, s, est):
    """Inscritas NÃO eliminadas com documentos no Wix ainda não lidos (ou reenviados depois da leitura)."""
    from regras import wix
    from regras.memoria import so_digitos
    from regras.monitor import precisa_ler
    envios = wix.envios_com_documentos()
    ents = []
    for _, r in dados.iterrows():
        emails = [str(r.get(k) or "").strip().lower() for k in ("email", "email_institucional")
                  if "@" in str(r.get(k) or "")]
        ents.append({"chave": so_digitos(r.get("cnpj")), "id_envio": str(r.get("id_envio") or ""),
                     "cnpj": r.get("cnpj"), "emails": emails, "nome": r.get("nome_entidade")})
    lig = wix.ligar(envios, ents)
    fila, sem_docs = [], 0
    for _, r in s.iterrows():
        if r["Status"] == "Eliminada":
            continue
        d = r["dig"]
        if len(set(d)) <= 1:  # CNPJ de teste (00000000000000): não é inscrição de verdade
            continue
        reg = est.get(d, {})
        envio = (lig.get(d) or (None, None))[0]
        if envio is None:
            sem_docs += 1
            continue
        if reg.get("doc_status", "pendente") != "pendente":
            continue  # a equipe já aprovou ou excluiu à mão
        if precisa_ler(reg, f"{envio.get('_id')}|{envio.get('_data')}", True):
            fila.append({"cnpj": d, "nome": r["Entidade"].strip(),
                         "motivo": "nunca lida" if not reg.get("doc_leitura") else "documentos reenviados"})
    return fila, sem_docs


def _sinal(fase, **dados):
    try:
        from regras import monitor
        monitor.publicar(fase, **dados)
    except Exception as erro:
        print(f"Monitor indisponível ({type(erro).__name__})", file=sys.stderr)


def _hoje_iso(serie):
    return serie.astype(str).str[:10] == rotina.hoje().isoformat()


def preparar():
    from regras import atualizacao, liberacao
    _sinal("preparando")
    wix = atualizacao.atualizar(origem="rotina diária")
    dados, s, est, _docs = _quadro()
    fila, sem_docs = _fila(dados, s, est)
    trava = liberacao.estado()
    liberada = bool(trava["liberada"])
    rotina.gravar_fila(fila, sem_documentos=sem_docs, leitura_liberada=liberada)
    _sinal("fila" if wix.get("ok") else "erro", pendentes=len(fila),
           bloqueada=not liberada, erro_liberacao=bool(trava.get("erro")))
    print(f"Wix ok: {bool(wix.get('ok'))} · novas: {wix.get('novas', 0)} · inscrições: {len(s)} · "
          f"novas hoje: {int(_hoje_iso(s['data_envio']).sum())} · na fila de leitura: {len(fila)} · "
          f"sem documentos: {sem_docs} · leitura liberada: {liberada}")
    return 0 if wix.get("ok") else 1


def _linha_lie(dados, s):
    from regras import lie
    base = lie.carregar()
    gerado = (base.get("fontes") or {}).get("gerado_em") or ""
    if not base.get("p"):
        return "dados da LIE ainda não publicados no sistema"
    linhas = [{"cnpj": r["dig"], "p19": dados.loc[i].get("p19"), "p20_lie": dados.loc[i].get("p20_lie")}
              for i, r in s.iterrows()]
    nao_conf, diverge = lie.conferir(linhas, base)
    pend = sum(1 for x in nao_conf if x.get("decisao") is None)
    return (f"{len(nao_conf)} dizem que executaram sem captação na LIE ({pend} aguardando decisão) · "
            f"{len(diverge)} dizem não ter projeto, mas têm" + (f" · dados de {gerado}" if gerado else ""))


def fechar():
    from regras import atualizacao, liberacao, receita
    dados, s, est, docs = _quadro()
    alvo = [d for d, v in docs.items() if v.get("cartao_data") and d not in receita.carregar_todas()]
    consultadas = 0
    if alvo:
        r = receita.consultar(alvo, quem="Rotina diária (robô do sistema)")
        consultadas = sum(1 for v in r.values() if v)
        receita._cache["dados"] = None
        dados, s, est, docs = _quadro()
    elim = set(s.loc[s["Status"] == "Eliminada", "dig"])
    cont = collections.Counter(v["resultado"] for d, v in docs.items() if d not in elim)
    nomes = dict(zip(s["dig"], s["Entidade"].str.strip()))
    hoje_br = rotina.hoje().strftime("%d/%m/%Y")
    lidas_cnpj = [d for d, reg in est.items() if (reg.get("doc_leitura") or {}).get("data") == hoje_br]
    lidas = [(nomes.get(d, "organização"), (docs.get(d) or {}).get("resultado", "?"),
              (docs.get(d) or {}).get("motivo", "")) for d in lidas_cnpj if d in nomes]
    novas = [(r["Entidade"].strip(), r["Status"], str(r["Motivo"] or ""))
             for _, r in s[_hoje_iso(s["data_envio"])].iterrows()]
    fila, sem_docs = _fila(dados, s, est)
    trava = liberacao.estado()
    texto = rotina.montar_resumo(
        rotina.hoje(), len(s), len(elim), cont, consultadas, _linha_lie(dados, s), novas, lidas,
        [(x["nome"], x["motivo"]) for x in fila], leitura_liberada=bool(trava["liberada"]))
    rotina.gravar_resumo(texto)
    rotina.gravar_fila(fila, sem_documentos=sem_docs, leitura_liberada=bool(trava["liberada"]))
    ultima = atualizacao.ultima() or {}
    _sinal("fim" if ultima.get("ok") else "erro", lidas=len(lidas), pendentes=len(fila),
           bloqueada=not trava["liberada"], erro_liberacao=bool(trava.get("erro")))
    print(f"Resumo gravado · inscrições: {len(s)} · lidas hoje: {len(lidas)} · ficaram na fila: {len(fila)} · "
          f"consultas à Receita: {consultadas}")
    return 0


if __name__ == "__main__":
    etapa = sys.argv[1] if len(sys.argv) > 1 else ""
    if etapa not in ("preparar", "fechar"):
        print("Use: python robo/rotina_diaria.py preparar|fechar")
        sys.exit(2)
    try:
        sys.exit(preparar() if etapa == "preparar" else fechar())
    except Exception as erro:  # sem traceback: o registro do GitHub é público
        _sinal("erro")
        print(f"::error::Rotina diária ({etapa}) falhou: {type(erro).__name__}")
        sys.exit(1)
