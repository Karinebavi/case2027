# -*- coding: utf-8 -*-
"""
Pontuação de cada inscrição — régua CASE 2027 (Etapa 1).

Curva assimétrica: nota máxima no perfil intermediário de cada bloco;
cai para os dois lados (iniciante demais ou avançada demais).
7 blocos, total máximo 70.

Para recalibrar, edite as TABELAS abaixo. Nenhuma tela precisa mudar.
"""
import re
import unicodedata
from datetime import datetime, date
import pandas as pd

from regras import anteriores, areas, localidade

# Mecanismos incentivados contados nas perguntas de elaboração/execução.
TOKENS = ["Esporte", "Cultura", "Infância", "Idoso", "PRONAS", "PRONON", "Emenda"]

# Blocos 1 e 2 — nº de mecanismos incentivados -> nota
NOTA_MECANISMO = {0: 5, 1: 10, 2: 3}  # 3 ou mais -> 2

# Bloco 3 — Composição da equipe (alvo: 3 a 5)
EQUIPE = {"1 ou 2": 8, "3 a 5": 10, "6 a 8": 4, "9 a 12": 3, "Mais de 12": 2}

# Perguntas eliminatórias do formulário (Regulamento 8.1): qualquer resposta que não
# comece com "Sim" elimina na Etapa 1. A 16 só passa com "Sim — os dois estão registrados".
ELIMINATORIAS = [
    ("estatuto", "14. Estatuto sem o esporte entre as finalidades"),
    ("mandato", "15. Mandato da diretoria não está em vigor"),
    ("registro", "16. Estatuto e ata não estão os dois registrados em cartório"),
    ("computador", "17. Sem computador com câmera e microfone"),
    ("internet", "18. Sem internet para as reuniões"),
    ("disponibilidade", "19. Sem 2h por semana para a mentoria"),
]
# 1 ano de funcionamento: data de abertura até 01/03/2026 (definida pela Karine em 16/11/2026;
# o regulamento v2 cita 15/01/2026).
CORTE_ABERTURA = date(2026, 3, 1)

# O CASE é para organizações sem fins lucrativos: nome de EMPRESA (Ltda, EIRELI,
# "sociedade limitada"; ou ME, EPP, MEI, S.A. no fim do nome) elimina na Etapa 1
# (decisão da Karine em 16/11/2026). Na Fase 2, o Cartão CNPJ confere a natureza jurídica.
_EMPRESA = re.compile(r"\b(ltda|eireli|sociedade limitada|microempreendedor)\b"
                      r"|[\s\-]+(me|epp|mei|s\.?\s?a\.?|s/a)\s*\.?\s*$")


def e_empresa(nome):
    s = unicodedata.normalize("NFKD", _txt(nome)).encode("ascii", "ignore").decode().lower().strip()
    return bool(_EMPRESA.search(s))

# Bloco 4 — Receita bruta anual (faixas do formulário FINAL; alvo: 51 a 150 mil).
# Curva mantida do quadro original (5, 8, 10, 3, 2), remapeada para as novas faixas.
RECEITA = {
    "Até R$ 25 mil": 5,
    "De R$ 25 mil a R$ 50 mil": 8,
    "De R$ 51 mil a R$ 150 mil": 10,
    "De R$ 151 mil a R$ 500 mil": 3,
    "Acima de R$ 500 mil": 2,
}

# Bloco 5 — Infraestrutura administrativa (alvo: espaço cedido)
INFRA_ADMIN = {
    "Não possui espaço próprio para gestão administrativa": 6,
    "Utiliza espaço cedido por parceiros ou instituições": 10,
    "Possui sede administrativa alugada": 7,
    "Possui sede administrativa própria": 5,
}

# Bloco 6 — Infraestrutura esportiva (alvo: instalações públicas/cedidas)
INFRA_ESP = {
    "Não possui local para as atividades": 6,
    "Utiliza instalações públicas ou cedidas por parceiros (praças, escolas, ginásios, etc.)": 10,
    "Possui espaço esportivo alugado": 7,
    "Possui espaço esportivo próprio": 5,
}


def _txt(v):
    return "" if v is None else str(v)


def _conta_mecanismos(texto):
    s = _txt(texto)
    # conta cada mecanismo uma vez (PRONAS/PRONON contam como um)
    n = sum(1 for t in ["Esporte", "Cultura", "Infância", "Idoso", "Emenda"] if t in s)
    if "PRONAS" in s or "PRONON" in s:
        n += 1
    return n


def _nota_mecanismo(n):
    return NOTA_MECANISMO.get(n, 2)  # 3 ou mais -> 2


def parse_data(v):
    s = _txt(v).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _anos(v, ref):
    d = parse_data(v)
    if d is None:
        return None
    return (ref - d).days / 365.25


def _so_digitos(v):
    return "".join(c for c in str(v) if c.isdigit())


def _resumo_mecanismos(texto):
    """Mecanismos incentivados reconhecidos na resposta (para a memória)."""
    s = _txt(texto)
    achados = [t for t in ["Esporte", "Cultura", "Infância", "Idoso", "Emenda"] if t in s]
    if "PRONAS" in s or "PRONON" in s:
        achados.append("PRONAS/PRONON")
    return ", ".join(achados) if achados else "nenhum"


def _blocos_detalhe(g):
    """Memória de cálculo de UMA inscrição: por bloco, o que respondeu, quantos
    pontos deu (de no máx. 10) e como foi contado. Usa as MESMAS tabelas do
    cálculo, então nunca diverge da nota."""
    out = []
    n_elab = _conta_mecanismos(g("p18"))
    out.append({"Bloco": "1 · Elaboração de projetos", "Resposta": _resumo_mecanismos(g("p18")),
                "Pontos": _nota_mecanismo(n_elab), "Máx": 10,
                "Como foi contado": f"{n_elab} mecanismo(s) incentivado(s) → {_nota_mecanismo(n_elab)} pts"})
    n_exec = _conta_mecanismos(g("p19"))
    out.append({"Bloco": "2 · Execução de projetos", "Resposta": _resumo_mecanismos(g("p19")),
                "Pontos": _nota_mecanismo(n_exec), "Máx": 10,
                "Como foi contado": f"{n_exec} mecanismo(s) executado(s) → {_nota_mecanismo(n_exec)} pts"})
    r3 = _txt(g("p21")).strip()
    out.append({"Bloco": "3 · Equipe", "Resposta": r3 or "—", "Pontos": EQUIPE.get(r3, 0),
                "Máx": 10, "Como foi contado": "faixa de pessoas na equipe"})
    r4 = _txt(g("p22")).strip()
    out.append({"Bloco": "4 · Receita bruta anual", "Resposta": r4 or "—", "Pontos": RECEITA.get(r4, 0),
                "Máx": 10, "Como foi contado": "faixa de receita (alvo: 51–150 mil)"})
    r5 = _txt(g("p23")).strip()
    out.append({"Bloco": "5 · Infraestrutura administrativa", "Resposta": r5 or "—",
                "Pontos": INFRA_ADMIN.get(r5, 0), "Máx": 10, "Como foi contado": "tipo de espaço de gestão"})
    r6 = _txt(g("p24")).strip()
    out.append({"Bloco": "6 · Infraestrutura esportiva", "Resposta": r6 or "—",
                "Pontos": INFRA_ESP.get(r6, 0), "Máx": 10, "Como foi contado": "tipo de espaço das atividades"})
    b7, como, canais = _digital(g)
    out.append({"Bloco": "7 · Presença digital", "Resposta": canais, "Pontos": b7, "Máx": 10,
                "Como foi contado": f"{como} → {b7} pts"})
    return out


def _digital(g):
    """Bloco 7 — (pontos, como foi contado, canais). Em 2027 vem da pergunta de
    marcar "Quais canais digitais a entidade tem hoje?"; nas bases antigas, dos
    campos de link (um por rede)."""
    marcados = _txt(g("canais")).lower()
    if marcados.strip():
        tem = {"site": "site" in marcados, "Instagram": "instagram" in marcados,
               "Facebook": "facebook" in marcados, "outra rede": "outra rede" in marcados}
    else:
        tem = {nome: _txt(g(k)).strip() != "" for nome, k in
               [("site", "site"), ("Instagram", "instagram"), ("Facebook", "facebook"), ("outra rede", "outra_rede")]}
    tem_site = tem["site"]
    tem_rede = tem["Instagram"] or tem["Facebook"] or tem["outra rede"]
    if tem_site and tem_rede:
        b7, como = 6, "site + redes sociais"
    elif tem_site:
        b7, como = 8, "só site"
    elif tem_rede:
        b7, como = 10, "só redes sociais"
    else:
        b7, como = 4, "sem canais digitais"
    return b7, como, ", ".join(nome for nome, sim in tem.items() if sim) or "nenhum"


# Rótulos curtos das respostas, para conferir na tabela do Resultado.
CURTO = {
    "Até R$ 25 mil": "até 25 mil", "De R$ 25 mil a R$ 50 mil": "25–50 mil",
    "De R$ 51 mil a R$ 150 mil": "51–150 mil", "De R$ 151 mil a R$ 500 mil": "151–500 mil",
    "Acima de R$ 500 mil": "acima de 500 mil",
    "Não possui espaço próprio para gestão administrativa": "não possui",
    "Utiliza espaço cedido por parceiros ou instituições": "cedido",
    "Possui sede administrativa alugada": "alugada", "Possui sede administrativa própria": "própria",
    "Não possui local para as atividades": "não possui",
    "Utiliza instalações públicas ou cedidas por parceiros (praças, escolas, ginásios, etc.)": "público/cedido",
    "Possui espaço esportivo alugado": "alugado", "Possui espaço esportivo próprio": "próprio",
}
_COM_TABELA = (2, 3, 4, 5)  # equipe, receita, infra adm., infra esp.: resposta fora da régua = 0


def conferencia(dados, mapa):
    """Conferência da nota na tabela do Resultado, numa passada só pela base:
    CNPJ (dígitos) -> 7 textos "pontos · resposta", na ordem dos blocos. Usa a
    MESMA conta da nota (_blocos_detalhe). Resposta preenchida que a régua não
    reconhece vira "0 · não reconhecida: …" — é o que a conferência precisa achar."""
    col = mapa.get("cnpj")
    out = {}
    for _, row in dados.iterrows():
        def g(ch):  # usada só nesta volta do laço
            c = mapa.get(ch)
            return row.get(c, "") if c else ""  # noqa: B023
        textos = []
        for i, b in enumerate(_blocos_detalhe(g)):
            resp = str(b["Resposta"]).strip()
            if resp in ("", "—"):
                textos.append(f"{b['Pontos']} · sem resposta")
            elif i in _COM_TABELA and b["Pontos"] == 0:
                textos.append(f"0 · não reconhecida: {resp[:40]}")
            else:
                textos.append(f"{b['Pontos']} · {CURTO.get(resp, resp)[:40]}")
        out[_so_digitos(row.get(col, ""))] = textos
    return out


def detalhar(dados, mapa, cnpj):
    """Memória de cálculo detalhada de uma entidade (localizada pelo CNPJ)."""
    col = mapa.get("cnpj")
    alvo = _so_digitos(cnpj)
    for _, row in dados.iterrows():
        if col and _so_digitos(row.get(col, "")) == alvo:
            # usada na hora, dentro desta volta do laço (não há captura tardia)
            return _blocos_detalhe(lambda ch: row.get(mapa.get(ch), "") if mapa.get(ch) else "")  # noqa: B023
    return []


def calcular(dados, mapa, hoje=None):
    """Devolve um DataFrame com a nota de cada bloco, o total e o status."""
    ref = hoje or date.today()
    ja_participaram = anteriores.carregar()  # lista do banco (vazia sem banco/testes)
    areas_vale = areas.carregar()            # cidades da Vale: só destaque, não muda a nota
    from regras import lie
    decisoes_lie = lie.decisoes()            # equipe decidiu não pontuar a LIE na 22 (09/12/2026)
    linhas = []
    for _, row in dados.iterrows():
        def g(chave):  # usada só nesta volta do laço
            col = mapa.get(chave)
            return row.get(col, "") if col else ""  # noqa: B023

        n_elab = _conta_mecanismos(g("p18"))
        p22 = _txt(g("p19"))
        if not lie.pontuar_lie_na_22(g("cnpj"), decisoes_lie):
            p22 = p22.replace("Esporte", "")  # a equipe não confirmou a execução na LIE
        n_exec = _conta_mecanismos(p22)
        b1 = _nota_mecanismo(n_elab)
        b2 = _nota_mecanismo(n_exec)
        b3 = EQUIPE.get(_txt(g("p21")).strip(), 0)
        b4 = RECEITA.get(_txt(g("p22")).strip(), 0)
        b5 = INFRA_ADMIN.get(_txt(g("p23")).strip(), 0)
        b6 = INFRA_ESP.get(_txt(g("p24")).strip(), 0)

        b7 = _digital(g)[0]

        # Regulamento CASE 2027, 8.1 e 4.1 c (aplicado em 16/11/2026, a pedido da Karine):
        # as perguntas 14 a 19 são ELIMINATÓRIAS — resposta diferente de "Sim" elimina
        # na Etapa 1. CNPJ aberto depois de 01/03/2026 também elimina (data definida pela
        # Karine). A eliminada continua visível no Ranking, com a nota e o motivo, mas
        # fica fora da posição e da Fase 2. Pergunta em branco não elimina: vira Atenção.
        eliminacao, motivos = [], []
        for chave, texto in ELIMINATORIAS:
            if not mapa.get(chave):
                continue  # pergunta que não existe neste formulário (ex.: base de 2026)
            resposta = _txt(g(chave)).strip().lower()
            if not resposta:
                motivos.append(f"{texto.split('.')[0]}. não respondida")
            elif not resposta.startswith("sim"):
                eliminacao.append(texto)
        # Quem já participou do CASE em outro ano não é classificado de novo (27/11/2026)
        participou = anteriores.conferir(g("cnpj"), g("nome_entidade"), ja_participaram)
        if participou:
            eliminacao.append(participou)
        if e_empresa(g("nome_entidade")):
            eliminacao.append("Empresa (Ltda/ME/EIRELI), não é organização sem fins lucrativos")
        abertura = parse_data(g("data_fundacao"))
        if abertura and abertura > CORTE_ABERTURA:
            eliminacao.append(f"CNPJ aberto em {abertura:%d/%m/%Y}, depois de {CORTE_ABERTURA:%d/%m/%Y}")
        anos = _anos(g("data_fundacao"), ref)  # informativo (coluna "Anos")
        # Estado e cidade padronizados (lista do IBGE): "BH", "belo horizonte - mg" e
        # "Belo Horisonte" viram Belo Horizonte/MG. O texto original fica na base.
        loc = localidade.local(g("cidade"), g("uf"))

        total = b1 + b2 + b3 + b4 + b5 + b6 + b7  # a nota aparece sempre, mesmo na eliminada
        status = "Eliminada" if eliminacao else "Em classificação"
        motivo = " · ".join(eliminacao + motivos)

        linhas.append({
            "Entidade": _txt(g("nome_entidade")),
            "CNPJ": _txt(g("cnpj")).strip(),
            "Cidade": loc["cidade"] or _txt(g("cidade")).strip(),
            "UF": loc["uf"] or _txt(g("uf")).strip(),
            "Região": loc["regiao"] or "(não identificada)",
            "Área Vale": areas.e_area(loc["cidade"], loc["uf"], areas_vale),
            "b1": b1, "b2": b2, "b3": b3, "b4": b4, "b5": b5, "b6": b6, "b7": b7,
            "Nota": total,
            "Status": status,
            "Motivo": motivo,
            "Anos": round(anos, 1) if anos is not None else None,
            "_data_fundacao": _txt(g("data_fundacao")),
            "_cidade_digitada": loc["original"], "_uf_digitada": loc["uf_original"],
            "_local_status": loc["status"], "_uf_status": loc["status_uf"],
            "_local_sugestao": loc["sugestao"], "_codigo_ibge": loc["codigo_ibge"],
        })
    return pd.DataFrame(linhas)
