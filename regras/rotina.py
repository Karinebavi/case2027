# -*- coding: utf-8 -*-
"""
Rotina diária do CASE 2027, dentro do sistema (pedido da Karine em 28/12/2026).

Quem faz o quê:
  - Robô do GitHub (robo/rotina_diaria.py, .github/workflows/rotina-diaria.yml):
      "preparar" no fim da tarde: busca as inscrições do Wix e monta a FILA de leitura;
      "fechar" à noite: consulta a Receita, conta os resultados e grava o RESUMO do dia.
  - Computador da Karine (tarefa agendada do Claude): só lê os documentos da fila e
    salva a leitura no sistema. Os documentos nunca saem daquele computador.
  - Tela "Rotina diária" (telas/rotina.py): mostra a fila, o resumo do dia e os anteriores.

No banco (tabela armazenamento):
  "rotina/fila"              -> {"data": "AAAA-MM-DD", "quando": iso, "itens": [{cnpj, nome, motivo}],
                                 "sem_documentos": n, "leitura_liberada": bool}
  "rotina/resumo/AAAA-MM-DD" -> texto do resumo do dia (markdown)
"""
import datetime as dt
import json

from regras import nuvem

CHAVE_FILA = "rotina/fila"
PREFIXO_RESUMO = "rotina/resumo/"
BR = dt.timezone(dt.timedelta(hours=-3))


def hoje():
    """Data de hoje no horário de Brasília (o servidor do GitHub roda em UTC)."""
    return dt.datetime.now(BR).date()


def gravar_fila(itens, sem_documentos=0, leitura_liberada=True, data=None):
    conteudo = {"data": (data or hoje()).isoformat(),
                "quando": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "itens": list(itens), "sem_documentos": int(sem_documentos),
                "leitura_liberada": bool(leitura_liberada)}
    nuvem.gravar({CHAVE_FILA: json.dumps(conteudo, ensure_ascii=False)})
    return conteudo


def ler_fila():
    """Fila do dia como foi montada pelo robô, ou None se ainda não existe."""
    texto = nuvem.ler(CHAVE_FILA)
    return json.loads(texto) if texto else None


def gravar_resumo(texto, data=None):
    nuvem.gravar({PREFIXO_RESUMO + (data or hoje()).isoformat(): texto})


def resumos():
    """{data ISO: texto}, do mais recente para o mais antigo."""
    tudo = nuvem.ler_prefixo(PREFIXO_RESUMO)
    datas = {k[len(PREFIXO_RESUMO):]: v for k, v in tudo.items()}
    return dict(sorted(datas.items(), reverse=True))


def data_br(iso):
    """'2026-12-28' -> '28/12/2026'."""
    try:
        return dt.date.fromisoformat(iso).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return str(iso)


def montar_resumo(data, total, eliminadas, contagem, consultadas, lie, novas, lidas, fila,
                  leitura_liberada=True):
    """Texto do resumo do dia. Só nomes de organizações (nunca CNPJ, pessoas ou contatos).

    novas: [(nome, situacao, motivo)] · lidas: [(nome, resultado, motivo)] · fila: [(nome, motivo)]
    """
    L = [f"#### Resumo do dia {data.strftime('%d/%m/%Y')}", "",
         f"- Inscrições no sistema: **{total}** · eliminadas: {eliminadas}",
         f"- Documentos (não eliminadas): {contagem.get('APTO', 0)} aptas · "
         f"{contagem.get('APTO_COM_AJUSTES', 0)} pendentes (com ajustes) · "
         f"{contagem.get('NAO_APTO', 0)} não aptas · {contagem.get('NAO_LIDA', 0)} sem leitura",
         f"- Cartões CNPJ de outra data consultados na Receita hoje: {consultadas}",
         f"- LIE: {lie}"]
    if not leitura_liberada:
        L.append("- **Leitura de documentos bloqueada** pela configuração da equipe (tela Documentos).")
    L += ["", f"**Inscrições novas hoje: {len(novas)}**", ""]
    L += [f"- {n} · {s}" + (f" ({m})" if s == "Eliminada" and m else "") for n, s, m in novas] or ["- nenhuma"]
    L += ["", f"**Documentos lidos hoje: {len(lidas)}**", ""]
    L += [f"- {n}: {r}" + (f" · {m}" if m else "") for n, r, m in lidas] or ["- nenhuma"]
    if fila:
        L += ["", f"**Ficaram para amanhã: {len(fila)}**", ""] + [f"- {n} ({m})" for n, m in fila]
    return "\n".join(L) + "\n"
