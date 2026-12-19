# -*- coding: utf-8 -*-
"""
Base acumulada de inscrições.

A cada arquivo que você importa, as inscrições são somadas a uma base única
que fica guardada em dados_base/inscricoes.csv. O CNPJ é a chave: se a mesma
entidade aparecer de novo, a versão mais recente (pela Data de envio)
substitui a antiga — a base não duplica, só cresce com as novas.

Onde fica guardada: com o Supabase configurado nos Secrets, no banco da
nuvem (chave "base/inscricoes.csv"); sem ele, nesta máquina/pasta.
"""
import io
import os
from datetime import datetime, timezone
import tempfile

import pandas as pd

from regras import normalizacao, nuvem
from regras.memoria import so_digitos
from regras.pontuacao import parse_data

PASTA = os.path.join(os.path.dirname(os.path.dirname(__file__)), "dados_base")
ARQUIVO = os.path.join(PASTA, "inscricoes.csv")
CHAVE_NUVEM = "base/inscricoes.csv"


def caminho():
    return ARQUIVO


def _vazia():
    return pd.DataFrame({chave: [] for chave in normalizacao.chaves()})


def carregar():
    """Lê a base acumulada (ou uma tabela vazia com as colunas canônicas)."""
    if nuvem.ativo():
        try:
            texto, versao = nuvem.ler_versao(CHAVE_NUVEM)
        except Exception as erro:
            nuvem.parar_com_erro(erro)
        base = _vazia() if texto is None else pd.read_csv(io.StringIO(texto), dtype=str, keep_default_na=False)
        base.attrs["versao_base"] = versao
        return base
    if os.path.exists(ARQUIVO):
        try:
            return pd.read_csv(ARQUIVO, dtype=str, keep_default_na=False)
        except Exception as exc:
            raise RuntimeError("Não foi possível ler a base local. Gravação interrompida.") from exc
    return _vazia()


def para_telas(df):
    """Esconde das telas as inscrições de teste (CNPJ com todos os dígitos iguais, ex.: 00000000000000).
    Elas continuam na base (o Wix as traria de volta), só não aparecem nem contam (09/12/2026)."""
    if df is None or len(df) == 0 or "cnpj" not in df.columns:
        return df
    dig = df["cnpj"].astype(str).str.replace(r"\D", "", regex=True)
    teste = dig.str.len().eq(14) & dig.map(lambda d: len(set(d)) == 1)
    return df[~teste].reset_index(drop=True) if teste.any() else df


def salvar(df):
    if nuvem.ativo():
        try:
            df.attrs["versao_base"] = nuvem.gravar_versao(
                CHAVE_NUVEM, df.to_csv(index=False), df.attrs["versao_base"])
        except Exception as erro:
            nuvem.parar_com_erro(erro)
        return
    os.makedirs(PASTA, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=PASTA, delete=False) as tmp:
        nome = tmp.name
    try:
        df.to_csv(nome, index=False, encoding="utf-8")
        os.replace(nome, ARQUIVO)
    finally:
        if os.path.exists(nome):
            os.unlink(nome)


def limpar():
    if nuvem.ativo():
        # antes de zerar, guarda uma cópia de segurança (dá pra recuperar)
        try:
            atual = nuvem.ler(CHAVE_NUVEM)
            if atual:
                carimbo = datetime.now().strftime("%Y%m%d-%H%M%S")
                nuvem.gravar({f"backup/inscricoes-{carimbo}.csv": atual})
            nuvem.apagar(CHAVE_NUVEM)
        except Exception as erro:
            nuvem.parar_com_erro(erro)
        return
    if os.path.exists(ARQUIVO):
        os.remove(ARQUIVO)


def _ordem_data(v):
    valor = str(v).strip()
    try:
        t = datetime.fromisoformat(valor.replace("Z", "+00:00"))
    except ValueError:
        d = parse_data(v)
        if not d:
            return 0
        try:
            t = datetime.fromisoformat(d.isoformat() + valor[10:])
        except ValueError:
            t = datetime.combine(d, datetime.min.time())
    if t.tzinfo:
        t = t.astimezone(timezone.utc)
    return ((t.toordinal() * 86400 + t.hour * 3600 + t.minute * 60 + t.second)
            * 1000000 + t.microsecond)


def acumular(base, novos):
    """Junta 'novos' (normalizados) à 'base' (normalizada), sem duplicar CNPJ.

    Devolve (base_final, cnpjs_novos, n_atualizados).
    """
    base = base.copy()
    novos = novos.copy()
    for df in (base, novos):
        if "cnpj" not in df.columns:
            df["cnpj"] = ""
    base["_cnpj"] = base["cnpj"].map(so_digitos)
    novos["_cnpj"] = novos["cnpj"].map(so_digitos)

    existentes = set(base["_cnpj"]) - {""}
    cnpjs_novos = sorted({c for c in novos["_cnpj"] if c and c not in existentes})
    n_atualizados = len({c for c in novos["_cnpj"] if c and c in existentes})

    juntas = pd.concat([base, novos], ignore_index=True)
    juntas["_ordem"] = juntas["data_envio"].map(_ordem_data) if "data_envio" in juntas.columns else 0
    # mantém a mais recente (maior data de envio) quando o CNPJ se repete
    if "id_envio" in juntas.columns:
        juntas["_desempate"] = juntas["id_envio"].fillna("").astype(str)
        juntas = juntas.sort_values(["_ordem", "_desempate"], kind="stable")
    else:
        juntas = juntas.sort_values("_ordem", kind="stable")
    com_cnpj = juntas[juntas["_cnpj"] != ""].drop_duplicates("_cnpj", keep="last")
    sem_cnpj = juntas[juntas["_cnpj"] == ""]
    if "id_envio" in sem_cnpj.columns:
        # sem CNPJ, a mesma inscrição do Wix (mesmo id de envio) não pode entrar duas vezes
        tem_id = sem_cnpj["id_envio"].astype(str).str.strip() != ""
        sem_cnpj = pd.concat([sem_cnpj[tem_id].drop_duplicates("id_envio", keep="last"), sem_cnpj[~tem_id]])
    final = pd.concat([com_cnpj, sem_cnpj], ignore_index=True)

    final = final.drop(columns=[c for c in ["_cnpj", "_ordem"] if c in final.columns])
    colunas = [c for c in normalizacao.chaves() if c in final.columns]
    final = final[colunas]
    final.attrs.update(base.attrs)
    return final, set(cnpjs_novos), n_atualizados
