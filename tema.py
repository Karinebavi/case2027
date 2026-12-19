# -*- coding: utf-8 -*-
"""
A "cara" do sistema — identidade visual do CASE (case.org.br): roxo como cor
principal, lavanda nas superfícies, laranja como acento.

Fontes, cores, bordas e raios ficam no tema oficial (.streamlit/config.toml).
Aqui só o que o tema não alcança: a cor dos títulos, legendas legíveis
(o Streamlit as deixa 40% transparentes), os cartões de indicador, a faixa de
andamento e o idioma da página (português, para leitores de tela).

Para ajustar a cor principal, mude ROXO aqui e primaryColor no config.toml.
"""
import streamlit as st

ROXO = "#9333EA"            # cor principal do CASE (botões, acento)
ROXO_ESCURO = "#3E087C"     # títulos
ROXO_HOVER = "#7E22CE"
LARANJA = "#FF9A2D"         # acento
LAVANDA = "#F2F0FC"         # superfície suave
LAVANDA_CHIP = "#EAE4FB"

# --- Paletas para GRÁFICOS e ESTADOS (use estas; não escreva hex solto nas telas) ---
SEQ_CASE = ["#9333EA", "#FF9A2D", "#B57BEE", "#3E087C", "#C2410C", "#6B6780", "#D8D8FF"]
ESCALA_ROXO = ["#F2F0FC", "#9333EA"]      # escala contínua (mapa/heatmap)
PRIMARIA_GRAF = ROXO                       # 1ª cor de destaque em gráficos
SECUNDARIA_GRAF = LARANJA                  # 2ª cor (comparativo/média)

# Cor da SITUAÇÃO — fonte ÚNICA. Versão pastel (fundo, texto) para células de tabela:
SEMAFORO = {
    "Classificada": ("#E4F1E8", "#1B5E20"),
    "Fila de espera": ("#FBF1DD", "#7A5412"),
    "Fora do perfil": ("#ECECEC", "#555555"),
    "Inelegível": ("#F6E4E4", "#8A2A2A"),
    "Eliminada": ("#F6E4E4", "#8A2A2A"),
}
# Versão saturada (uma cor) para barras/fatias de gráfico:
SEMAFORO_FORTE = {
    "Classificada": "#2E7D32", "Fila de espera": "#C99A2E",
    "Fora do perfil": "#9E9E9E", "Inelegível": "#B84A4A", "Eliminada": "#B84A4A",
}
# "Quadradinhos" de status (fundo, texto) da Documental — mesma paleta do semáforo.
COR_STATUS = {
    "verde": SEMAFORO["Classificada"], "amarelo": SEMAFORO["Fila de espera"],
    "vermelho": SEMAFORO["Inelegível"], "cinza": SEMAFORO["Fora do perfil"],
}

_CSS = f"""
<style>
:root {{ --heading: {ROXO_ESCURO}; --muted-fg: #625E75; --border: #E4DFF2; --lavanda: {LAVANDA}; }}

/* Títulos no roxo escuro da marca (a fonte vem do tema) */
.stApp h1, .stApp h2, .stApp h3, .stApp h4 {{ color: var(--heading); }}
.stApp h1 {{ letter-spacing: -0.01em; margin-bottom: 0.1rem; }}

/* Legendas legíveis: sem a transparência padrão (contraste 2,4 -> 6,1) */
[data-testid="stCaptionContainer"] {{ opacity: 1 !important; color: var(--muted-fg); }}

/* Cartões de indicador */
[data-testid="stMetric"] {{
    background: #FFFFFF; border: 1px solid var(--border); border-radius: 10px; padding: 12px 16px;
}}
[data-testid="stMetricValue"] {{ color: var(--heading); }}
[data-testid="stMetricLabel"], [data-testid="stMetricLabel"] * {{
    white-space: normal !important; overflow: visible !important; text-overflow: clip !important;
}}

/* A tabela e o formulário ocupam a largura disponível em notebooks. */
[data-testid="stMainBlockContainer"] {{
    padding: 3.7rem clamp(1rem, 3vw, 3.5rem) 2.5rem;
    max-width: 1500px;
}}
.stApp h1 {{ font-size: 1.85rem; padding: .2rem 0 .35rem; letter-spacing: -.04em; }}
.stApp h3 {{ font-size: 1.15rem; line-height: 1.35; }}
[data-testid="stSidebarNav"] a[aria-current="page"] {{
    background: #ede6fc; box-shadow: inset 3px 0 0 {ROXO}; border-radius: 7px;
}}
[data-testid="stSidebarNav"] a[aria-current="page"] p {{ color: {ROXO_ESCURO}; font-weight: 650; }}
[data-testid="stMetric"] {{ padding: .55rem .72rem; height: 100%; }}
[data-testid="stMetricLabel"] p {{ font-size: .8rem; overflow-wrap: normal; }}
[data-testid="stMetricValue"] {{ font-size: 1.55rem; font-weight: 650; }}
[data-testid="stDataFrame"] {{ border-radius: 10px; }}
.case-resumo {{
    display: grid; grid-template-columns:repeat(auto-fit,minmax(105px,1fr));
    background: #faf9ff; border: 1px solid var(--border); border-radius: 12px;
    padding: .65rem 0; gap: .5rem 0;
}}
.case-resumo div {{ padding: 0 .8rem; border-inline-start:1px solid #e8e3f6; }}
.case-resumo div:first-child {{ border: none; }}
.case-resumo span {{ display:block; font-size:.8rem; color:#554d68; }}
.case-resumo strong {{ font-size:1.42rem; color:var(--heading); font-variant-numeric:tabular-nums; }}
.case-resumo div:first-child strong {{ color:#6421ad; }}
@media(max-width: 740px) {{
    [data-testid="stMainBlockContainer"] {{padding:3.6rem 1rem 2rem;}}
    .case-resumo {{grid-template-columns:repeat(2,minmax(0,1fr));}}
    .case-resumo div:nth-child(odd) {{border:0;}}
    .case-resumo strong {{font-size:1.12rem;}}
}}
/* Seleção de texto e barra de progresso na cor da marca */
::selection {{ background: {LAVANDA_CHIP}; color: {ROXO_ESCURO}; }}
[data-testid="stProgress"] [role="progressbar"] > div {{ background-color: {ROXO}; }}
</style>
"""

# A página é em português (leitores de tela pronunciam certo).
_IDIOMA = "<script>document.documentElement.lang = 'pt-BR';</script>"


def aplicar():
    st.html(_CSS)
    st.html(_IDIOMA, unsafe_allow_javascript=True)
