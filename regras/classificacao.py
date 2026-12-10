# -*- coding: utf-8 -*-
"""
Classificação — ranking único nacional por nota (sem cota por região).
Desempate: organização mais antiga (data de fundação anterior).

Devolve, para cada inscrição, a 'Posição' e a 'Situação':
  Classificada    -> dentro do número de vagas
  Fila de espera  -> abaixo da linha de corte (das vagas)
  Eliminada       -> respondeu "Não" numa eliminatória (14 a 19) ou abriu o CNPJ
                     depois de 01/03/2026 (Regulamento 8.1); sem posição, fora da Fase 2,
                     mas visível com a nota e o motivo.
"""
from datetime import date

from regras import pontuacao as pont


def classificar(scored, vagas, docs=None):
    """docs: {cnpj: {"resultado", "motivo", "aviso"}} (regras/doc_status.py). Com docs, a análise
    documental entra no Ranking (Karine, 08/12/2026): só quem está APTA nos documentos ganha posição;
    as demais em classificação ficam "Pendente (documentos)" ou "Aguardando leitura", sem posição."""
    from regras.memoria import so_digitos
    df = scored.copy()
    dig = df["CNPJ"].map(so_digitos) if "CNPJ" in df.columns else None
    if docs is not None and dig is not None:
        res = dig.map(lambda d: (docs.get(d) or {}).get("resultado", "NAO_LIDA"))
        df["Documentos"] = res
        df["Docs motivo"] = dig.map(lambda d: (docs.get(d) or {}).get("motivo", ""))
        df["Aviso"] = dig.map(lambda d: (docs.get(d) or {}).get("aviso", ""))
        df["Cartão Receita"] = dig.map(lambda d: (docs.get(d) or {}).get("cartao_receita", ""))

    def chave(i):
        d = pont.parse_data(df.loc[i, "_data_fundacao"]) or date.max
        return (-int(df.loc[i, "Nota"]), d)  # maior nota primeiro; mais antiga primeiro

    if docs is not None and "Documentos" in df.columns:
        # estatuto sem esporte nenhum (Karine, 10/12/2026): eliminada, como na Etapa 1
        for i in df.index[(df["Documentos"] == "ELIMINADA") & (df["Status"] == "Em classificação")]:
            df.loc[i, "Status"] = "Eliminada"
            if "Motivo" in df.columns:
                m = str(df.loc[i, "Motivo"] or "").strip()
                df.loc[i, "Motivo"] = "; ".join(x for x in [m, "Estatuto sem esporte nas finalidades"] if x)
    em_classificacao = [i for i in df.index if df.loc[i, "Status"] == "Em classificação"]
    df["Posição"] = None
    df["Situação"] = df["Status"]  # todas "Em classificação" na Fase 1; vira Classificada/Fila abaixo
    if docs is not None and "Documentos" in df.columns:
        pendentes = [i for i in em_classificacao if df.loc[i, "Documentos"] != "APTO"]
        for i in pendentes:
            df.loc[i, "Situação"] = ("Aguardando leitura" if df.loc[i, "Documentos"] == "NAO_LIDA"
                                     else "Pendente (documentos)")
        em_classificacao = [i for i in em_classificacao if i not in set(pendentes)]
    ordem = sorted(em_classificacao, key=chave)
    for posicao, i in enumerate(ordem, start=1):
        df.loc[i, "Posição"] = posicao
        df.loc[i, "Situação"] = "Classificada" if posicao <= vagas else "Fila de espera"
    return df


def classificar_fase2(scored, verdicts, vagas):
    """
    3ª classificação (Fase 2), a partir das conferências de documentos:
      - exclui as conferidas com documento NÃO conforme;
      - as com esporte no Instagram ganham peso 2x na nota;
      - re-ranqueia o que sobrou (as excluídas abrem espaço para a fila);
      - o corte continua no número de vagas.
    Só entram as que estavam 'Em classificação' na Fase 1.
    """
    em = scored[scored["Status"] == "Em classificação"].copy()

    def excluida(cnpj):
        v = verdicts.get(cnpj, {})
        return bool(v.get("conferida") and not v.get("documentos_ok"))

    def nota_fase2(linha):
        v = verdicts.get(linha["CNPJ"], {})
        base = int(linha["Nota"])
        if v.get("conferida") and v.get("documentos_ok") and v.get("tem_esporte"):
            return base * 2
        return base

    em["Excluída"] = em["CNPJ"].map(excluida)
    em["Nota Fase 2"] = em.apply(nota_fase2, axis=1)

    def chave(i):
        d = pont.parse_data(em.loc[i, "_data_fundacao"]) or date.max
        return (-int(em.loc[i, "Nota Fase 2"]), d)

    ordem = sorted([i for i in em.index if not em.loc[i, "Excluída"]], key=chave)

    em["Posição Fase 2"] = None
    em["Situação Fase 2"] = "—"
    em.loc[em["Excluída"], "Situação Fase 2"] = "Excluída (documento)"
    for posicao, i in enumerate(ordem, start=1):
        em.loc[i, "Posição Fase 2"] = posicao
        em.loc[i, "Situação Fase 2"] = "Classificada" if posicao <= vagas else "Fila de espera"
    return em
