# -*- coding: utf-8 -*-
"""
Resultado dos DOCUMENTOS de cada inscrita, para o Ranking (decisão da Karine, 08/12/2026):
a Fase 2 deixou de ser uma etapa à parte — a análise documental é requisito de todas, e só
quem está APTA nos documentos ganha posição no Ranking. As demais ficam "pendentes", com o
motivo e a situação do aviso (e-mail/WhatsApp enviado, aguardando nova inscrição...).

Resultado de cada uma (reaplicando as regras atuais à leitura guardada, como a tela Documentos):
  APTO       -> classifica
  AJUSTES    -> pendente (o que falta ajustar)
  NAO_APTO   -> pendente (não apta)
  ELIMINADA  -> eliminada (Karine, 10/12/2026: estatuto sem esporte nenhum; sem aviso)
  NAO_LIDA   -> aguardando a leitura dos documentos
Decisão manual da equipe na tela Documentos vale por cima: aprovada = APTO; excluída = NAO_APTO.
"""
from regras.memoria import so_digitos
from regras.pontuacao import parse_data

APTO, AJUSTES, NAO_APTO, NAO_LIDA = "APTO", "APTO_COM_AJUSTES", "NAO_APTO", "NAO_LIDA"
ELIMINADA = "ELIMINADA"
MOTIVO_SEM_ESPORTE = "Estatuto sem esporte nas finalidades"
ROTULO = {APTO: "Apta", AJUSTES: "Com ajustes", NAO_APTO: "Não apta", NAO_LIDA: "Não lida",
          ELIMINADA: "Eliminada"}
_ESPERA = {"resposta": "aguardando resposta", "nova_inscricao": "aguardando nova inscrição"}


def revisao(reg):
    """Só considera a evidência revista para a versão em que ela foi constatada."""
    rev = reg.get("doc_revisao") or {}
    versao = (reg.get("doc_auto") or {}).get("versao")
    if (versao and rev.get("versao") == versao and rev.get("data_leitura")
            and rev["data_leitura"] == (reg.get("doc_leitura") or {}).get("data")):
        return rev
    return {}


def leitura_atual(reg):
    return revisao(reg).get("leitura_revisada") or reg.get("doc_leitura") or {}


def dados_conferidos(dados, estado):
    """Corrige apenas a cópia de cálculo e somente no envio conferido."""
    if "id_envio" not in dados or "cnpj" not in dados:
        return dados
    ajustes = {d: revisao(r) for d, r in estado.items() if r.get("doc_revisao")}
    if not ajustes:
        return dados
    saida = dados.copy()
    for i, row in dados.iterrows():
        rev = ajustes.get(so_digitos(row["cnpj"]))
        if not rev or not row["id_envio"] or row["id_envio"] != rev["versao"].split("|")[0]:
            continue
        if rev.get("abertura") and str(row.get("data_fundacao")) == rev.get("data_original"):
            saida.at[i, "data_fundacao"] = rev["abertura"]
        est = (leitura_atual(estado[so_digitos(row["cnpj"])]).get("leitura") or {}).get("estatuto") or {}
        fin = est.get("finalidade") or {}
        if (rev.get("leitura_revisada") and fin.get("local") == "artigo_de_finalidades"
                and fin.get("artigo") and fin.get("trecho")):
            saida.at[i, "estatuto"] = "Sim"
    return saida


def _inscricoes(dados):
    """cnpj -> (data de envio, cidade/UF) da inscrição mais recente."""
    saida = {}
    for _, r in dados.iterrows():
        d = so_digitos(r.get("cnpj", ""))
        cid = "/".join(str(r.get(k, "") or "").strip() for k in ("cidade", "uf") if str(r.get(k, "") or "").strip())
        saida[d] = (parse_data(r.get("data_envio", "")), cid or None)
    return saida


def resultados(estado, dados, receita=None, avisos_docs=None):
    """{cnpj: {"resultado", "motivo", "aviso"}} para todas as inscritas da base."""
    from leitura import regras_ia
    receita, avisos_docs = receita or {}, avisos_docs or {}
    insc = _inscricoes(dados)
    saida = {}
    for d, (data_env, cid) in insc.items():
        reg = estado.get(d) or {}
        lido = leitura_atual(reg).get("leitura")
        motivo, pontos, cartao_data, cartao_receita, confira = "", [], False, "", []
        if reg.get("doc_status") == "aprovada":
            res, motivo = APTO, "aprovada pela equipe"
        elif reg.get("doc_status") == "excluida":
            res, motivo = NAO_APTO, reg.get("doc_motivo") or "excluída pela equipe"
        elif not lido:
            res = NAO_LIDA
        else:
            try:
                av = regras_ia.avaliar(lido, cnpj=d, data_inscricao=data_env, cidade_uf=cid, receita=receita.get(d))
                res = av["resultado"]
                if av.get("elimina"):  # estatuto sem esporte: elimina, sem pedir correção
                    saida[d] = {"resultado": ELIMINADA, "motivo": MOTIVO_SEM_ESPORTE, "aviso": "",
                                "pontos": [], "cartao_data": False, "cartao_receita": ""}
                    continue
                pior = [i for i in av["itens"] if i["status"] == "NAO_APTO"] or \
                       [i for i in av["itens"] if i["status"] != "OK"]
                motivo = "; ".join(f"{i['item']}: {i['motivo']}" for i in pior[:2])
                # "Confira visualmente" é tarefa da equipe (olhar o documento), não da organização:
                # fica fora do aviso; se só sobrar isso, a pendência é da equipe (aprovar em Documentos)
                pontos = [f"{i['item']}: {i['motivo']}" for i in av["itens"] if i["status"] not in ("OK", "CONFIRA")]
                # o que a equipe precisa olhar no documento (onde e o que conferir)
                confira = [f"{i['item']}: {i['motivo']}" for i in av["itens"] if i["status"] == "CONFIRA"]
                if res == AJUSTES and not pontos:
                    motivo = "Conferência da equipe: " + motivo
                # cartão de outro dia: a consulta na Receita pode resolver sem reenvio
                # (21/12/2026) cartão não enviado também: a consulta na Receita pode valer no lugar dele
                cartao_data = any(i["item"] in ("Data de emissão", "Cartão CNPJ") and i["status"] != "OK"
                                  for i in av["itens"])
                # cartão de outra data resolvido pela consulta na Receita ("tiramos um novo")
                if any("confirmado na Receita" in i["motivo"] or "consultado na Receita" in i["motivo"]
                       for i in av["itens"]):
                    cartao_receita = f"Cartão novo tirado na Receita em {(receita.get(d) or {}).get('quando', '')}"
            except Exception as erro:  # nunca derruba o Ranking
                print(f"[doc_status] {type(erro).__name__}")
                res = (reg.get("doc_auto") or {}).get("resultado") or NAO_LIDA
        a = avisos_docs.get(d) or {}
        aviso = ""
        if a.get("avisada_em"):
            aviso = f"avisada em {str(a['avisada_em'])[:5]}" + \
                    (f" · {_ESPERA[a['espera']]}" if a.get("espera") in _ESPERA else "")
        saida[d] = {"resultado": res, "motivo": motivo, "aviso": aviso, "pontos": pontos,
                    "cartao_data": cartao_data, "cartao_receita": cartao_receita, "confira": confira}
    return saida
