# -*- coding: utf-8 -*-
"""
Ponte para o Sistema de Acompanhamento (mentorias) — Karine, 10/12/2026.

As SELECIONADAS (as "vagas" melhores aprovadas nas duas fases) entram sozinhas no sistema
de acompanhamento, sem cadastrar de novo. Vai junto a ficha da inscrição (contatos, redes,
modalidades, beneficiários), o resultado dos documentos e os PDFs (copiados do Wix para o
Storage privado do acompanhamento). Nada da entrevista vai (parecer e relato ficam aqui):
lá a entidade enxerga a própria ficha.

Do lado de lá, a função receber_da_selecao() (supabase/schema.sql do case-sistema) cria ou
atualiza pelo CNPJ, acha o mentor pelo primeiro nome, libera o e-mail da entidade e deixa
inativa quem saiu da lista. Nada é apagado.

Secrets (sem eles a ponte fica desligada e nada muda aqui):
  [acompanhamento]
  url = "https://<projeto>.supabase.co"
  chave = "<chave secreta do projeto do acompanhamento>"
"""
import hashlib
import json
import os
import re
import time

import requests
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

try:
    import streamlit as st
except Exception:  # pragma: no cover - fora do Streamlit
    st = None

from regras import nuvem
from regras.memoria import so_digitos

TIMEOUT = 30
CHAVE_ULTIMO = "acompanhamento/ultimo_envio"
BUCKET = "documentos"

# Campos da inscrição que vão na ficha (nada de entrevista)
CAMPOS_FICHA = ["responsavel", "email", "email_institucional", "whatsapp", "presidente",
                "data_fundacao", "beneficiarios", "modalidades", "outra_modalidade",
                "canais", "site", "instagram", "facebook", "outra_rede", "projetos_3anos", "p20_lie"]
ROTULO_DOC = {"cartao_cnpj": "Cartão CNPJ", "estatuto": "Estatuto", "ata": "Ata de eleição"}


def _limpo(valor):
    return str(valor or "").strip().strip("\"'").strip()


def _config():
    cfg = {}
    try:
        if st is not None and "acompanhamento" in st.secrets:
            cfg = dict(st.secrets["acompanhamento"])
    except Exception:
        cfg = {}
    url = _limpo(cfg.get("url") or os.environ.get("ACOMPANHAMENTO_URL")).rstrip("/")
    chave = _limpo(cfg.get("chave") or os.environ.get("ACOMPANHAMENTO_CHAVE"))
    for sufixo in ("/rest/v1", "/rest"):
        if url.endswith(sufixo):
            url = url[: -len(sufixo)].rstrip("/")
    return (url, chave) if url and chave else None


def ativo() -> bool:
    return _config() is not None


def _headers(extra=None):
    _url, chave = _config()
    h = {"apikey": chave, "Content-Type": "application/json"}
    if chave.startswith("eyJ"):  # chave antiga (JWT) também vai no Authorization
        h["Authorization"] = f"Bearer {chave}"
    if extra:
        h.update(extra)
    return h


def _texto(v):
    if v is None:
        return ""
    try:
        if v != v:  # NaN do pandas
            return ""
    except Exception:
        pass
    return str(v).strip()


def _email(linha):
    for k in ("email", "email_institucional"):
        e = _texto(linha.get(k)).lower()
        if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e):
            return e
    return ""


UFS = {"AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA", "PB", "PR",
       "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO"}


class Selecao(BaseModel):
    posicao: int | None = None
    nota: float | None = None
    regiao: str = ""


class Documental(BaseModel):
    situacao: str = "pendente"
    resultado: str = ""
    data: str = ""
    arquivos: list[str] = []
    conferencia: dict = {}
    observacao: str = ""
    parecer: str = ""


class Ficha(BaseModel):
    """Contatos e redes da inscrição (texto livre) + seleção + documentos."""
    model_config = ConfigDict(extra="allow")
    selecao: Selecao = Selecao()
    documental: Documental = Documental()


class EntidadeEnvio(BaseModel):
    """O formato que o acompanhamento espera em receber_da_selecao().
    CNPJ e nome são obrigatórios: sem eles a entidade não vai (e aparece o aviso na tela).
    UF e e-mail fora do padrão não barram: vão vazios, para a coordenação completar lá."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    cnpj: str = Field(pattern=r"^\d{14}$")
    nome: str = Field(min_length=2)
    cidade: str = ""
    uf: str = ""
    modalidade: str = ""
    mentor: str = ""
    email: str = ""
    ficha: Ficha = Ficha()

    @field_validator("uf")
    @classmethod
    def _uf(cls, v):
        v = v.upper()
        return v if v in UFS else ""

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        v = v.lower()
        return v if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v) else ""


MOTIVOS = {"cnpj": "CNPJ incompleto", "nome": "sem nome"}


def validar(lista):
    """Separa o que pode ir do que está com dado faltando.
    Devolve (validas, recusadas): validas no formato do envio; recusadas [{nome, cnpj, motivo}]."""
    validas, recusadas = [], []
    for item in lista:
        try:
            validas.append(EntidadeEnvio.model_validate(item).model_dump())
        except ValidationError as erro:
            campos = {str(e["loc"][0]) for e in erro.errors() if e.get("loc")}
            motivo = ", ".join(MOTIVOS.get(c, f"campo {c} com problema") for c in sorted(campos))
            recusadas.append({"nome": _texto(item.get("nome")) or "(sem nome)",
                              "cnpj": _texto(item.get("cnpj")), "motivo": motivo})
    return validas, recusadas


def montar_lista(sel, base_por_cnpj, estado):
    """Lista que vai para o acompanhamento, uma entrada por SELECIONADA (sem reservas).
    sel: DataFrame do funil (colunas Entidade, CNPJ, Cidade, UF, Região, Posição, Nota, Fase, dig).
    base_por_cnpj: {cnpj só dígitos: linha da base de inscrições (dict)}.
    estado: processo por CNPJ (doc_status, doc_auto, doc_parecer, entrevista_mentor...)."""
    saida = []
    for _, r in sel[sel["Fase"] == "Selecionada"].sort_values("Posição").iterrows():
        dig = r.get("dig") or so_digitos(r.get("CNPJ", ""))
        if not dig:
            continue
        linha = base_por_cnpj.get(dig, {})
        reg = estado.get(dig) or {}
        auto = reg.get("doc_auto") or {}
        ficha = {k: _texto(linha.get(k)) for k in CAMPOS_FICHA if _texto(linha.get(k))}
        ficha["selecao"] = {
            "posicao": int(r["Posição"]) if _texto(r.get("Posição")) else None,
            "nota": float(r["Nota"]) if _texto(r.get("Nota")) else None,
            "regiao": _texto(r.get("Região")),
        }
        ficha["documental"] = {
            "situacao": reg.get("doc_status") or "pendente",
            "resultado": auto.get("resultado") or "",
            "data": auto.get("data") or "",
            "arquivos": auto.get("arquivos") or [],
            "conferencia": reg.get("doc_check") or {},
            "observacao": reg.get("doc_obs") or "",
            "parecer": reg.get("doc_parecer") or "",
        }
        saida.append({
            "cnpj": dig,
            "nome": _texto(r.get("Entidade")) or _texto(linha.get("nome_entidade")),
            "cidade": _texto(r.get("Cidade")) or _texto(linha.get("cidade")),
            "uf": _texto(r.get("UF")) or _texto(linha.get("uf")),
            "modalidade": _texto(linha.get("modalidades")),
            "mentor": _texto(reg.get("entrevista_mentor")),
            "email": _email(linha),
            "ficha": ficha,
        })
    return saida


def assinatura(lista) -> str:
    """Muda quando qualquer coisa da lista muda (evita reenviar a cada clique)."""
    return hashlib.sha256(json.dumps(lista, sort_keys=True, ensure_ascii=False, default=str)
                          .encode("utf-8")).hexdigest()


def enviar(lista):
    """Chama receber_da_selecao no acompanhamento. Devolve [{cnpj, id, tem_documentos}]."""
    url, _ = _config()
    r = requests.post(f"{url}/rest/v1/rpc/receber_da_selecao", headers=_headers(),
                      json={"p_lista": lista}, timeout=TIMEOUT)
    if r.status_code >= 300:  # LGPD: no log só o código, nunca o corpo
        raise RuntimeError(f"acompanhamento: HTTP {r.status_code}")
    return r.json() or []


def _nome_arquivo(grupo, i, nome):
    ext = os.path.splitext(nome or "")[1].lower()
    ext = ext if ext in (".pdf", ".png", ".jpg", ".jpeg") else ".pdf"
    return f"{grupo}_{i}{ext}"


def _tipo(nome):
    ext = os.path.splitext(nome)[1].lower()
    return {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg"}.get(ext, "application/octet-stream")


def subir_documentos(entidade_id, arquivos):
    """Copia os arquivos {grupo: [(nome, bytes)]} para o Storage e anota na ficha da entidade."""
    url, _ = _config()
    anotados = []
    for grupo, lst in arquivos.items():
        for i, (nome, conteudo) in enumerate(lst, start=1):
            caminho = f"{entidade_id}/{_nome_arquivo(grupo, i, nome)}"
            r = requests.post(f"{url}/storage/v1/object/{BUCKET}/{caminho}",
                              headers=_headers({"Content-Type": _tipo(caminho), "x-upsert": "true"}),
                              data=conteudo, timeout=120)
            if r.status_code >= 300:
                raise RuntimeError(f"acompanhamento storage: HTTP {r.status_code}")
            anotados.append({"tipo": ROTULO_DOC.get(grupo, grupo), "nome": nome, "caminho": caminho})
    if not anotados:
        return 0
    r = requests.get(f"{url}/rest/v1/entidades", headers=_headers(),
                     params={"id": f"eq.{entidade_id}", "select": "ficha"}, timeout=TIMEOUT)
    if r.status_code >= 300:
        raise RuntimeError(f"acompanhamento ficha: HTTP {r.status_code}")
    ficha = (r.json() or [{}])[0].get("ficha") or {}
    ficha["documentos"] = anotados
    r = requests.patch(f"{url}/rest/v1/entidades", headers=_headers(), params={"id": f"eq.{entidade_id}"},
                       json={"ficha": ficha}, timeout=TIMEOUT)
    if r.status_code >= 300:
        raise RuntimeError(f"acompanhamento ficha: HTTP {r.status_code}")
    return len(anotados)


def _envios_por_cnpj():
    """Envio mais recente do Wix com anexos, por CNPJ (só os endereços, sem baixar)."""
    from regras import wix
    if not wix.ativo():
        return {}
    saida = {}
    for e in wix.envios_com_documentos():  # do mais novo ao mais antigo
        d = so_digitos(e.get("cnpj", ""))
        if d and d not in saida:
            saida[d] = e
    return saida


def sincronizar(sel, dados, estado, forcar=False):
    """Envia as selecionadas se algo mudou desde o último envio e copia os documentos de quem
    ainda não tem. Devolve um resumo para a tela ({enviadas, documentos, erro}) ou None se
    a ponte está desligada. Nunca derruba a tela."""
    if not ativo():
        return None
    try:
        base = {}
        for _, row in dados.iterrows():
            d = so_digitos(row.get("cnpj", ""))
            if d:
                base[d] = row.to_dict()
        lista, recusadas = validar(montar_lista(sel, base, estado))
        if not lista:
            return {"enviadas": 0, "documentos": 0, "erro": "", "recusadas": recusadas}
        ass = assinatura(lista)
        anterior = {}
        if nuvem.ativo():
            anterior = json.loads(nuvem.ler(CHAVE_ULTIMO) or "{}")
        resposta = None
        # documentos que faltaram (ainda não estavam no Wix): tenta de novo a cada 6 horas
        tentar_docs = anterior.get("faltam_documentos") and time.time() - anterior.get("ts", 0) > 6 * 3600
        if forcar or anterior.get("assinatura") != ass or tentar_docs:
            resposta = enviar(lista)
        if resposta is None:
            return {"enviadas": len(lista), "documentos": 0, "erro": "", "quando": anterior.get("quando", ""),
                    "recusadas": recusadas}
        docs, faltam = 0, []
        sem_docs = [x for x in resposta if not x.get("tem_documentos")]
        if sem_docs:
            from regras import wix
            envios = _envios_por_cnpj()
            for x in sem_docs:
                envio = envios.get(x["cnpj"])
                if not envio:
                    faltam.append(x["cnpj"])
                    continue
                docs += subir_documentos(x["id"], wix.baixar_envio(envio))
        import datetime as dt
        quando = dt.datetime.now().strftime("%d/%m/%Y %H:%M")
        if nuvem.ativo():
            nuvem.gravar({CHAVE_ULTIMO: json.dumps({"assinatura": ass, "quando": quando, "ts": time.time(),
                                                     "faltam_documentos": bool(faltam)})})
            nuvem.registrar("acompanhamento", {"enviadas": len(lista), "documentos": docs})
        return {"enviadas": len(lista), "documentos": docs, "erro": "", "quando": quando, "recusadas": recusadas}
    except Exception as erro:
        print(f"[acompanhamento] {type(erro).__name__}")
        return {"enviadas": 0, "documentos": 0, "erro": str(erro)[:200]}
