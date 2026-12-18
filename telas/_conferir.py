# -*- coding: utf-8 -*-
"""
Conferência da equipe ("Confira visualmente"): quando a leitura dos documentos
só deixou pontos para a EQUIPE olhar (nada a pedir à organização). A mesma
caixa aparece no Ranking ("A resolver") e no topo da tela Documentos (pedido da
Karine, 16/12/2026): escolher a organização, ver o que conferir, abrir o
documento ali mesmo e aprovar.
"""
import streamlit as st

from telas import _calculo


def da_equipe(docs, nomes):
    """Organizações (dígitos do CNPJ) cuja única pendência é a conferência da equipe."""
    return [d for d in nomes if str((docs.get(d) or {}).get("motivo", "")).startswith("Conferência da equipe")]


def caixa(docs, nomes, baixar, titulo, chave):
    """docs: resultado de doc_status; nomes: {dig: nome}; baixar(dig) -> arquivos ou None."""
    from regras import processo
    from telas import documental
    equipe = da_equipe(docs, nomes)
    if not equipe:
        return
    with st.expander(f"{titulo} · {len(equipe)}", icon=":material/visibility:"):
        st.caption("A leitura deixou um ponto para a equipe olhar no documento. Nada é pedido à organização: "
                   "veja o que conferir, abra o documento aqui e aprove.")
        dig = st.selectbox("Organização", equipe, format_func=nomes.get, key=f"{chave}_conferir_org")
        st.markdown("**O que conferir**")
        for item in (docs.get(dig) or {}).get("confira") or []:
            st.markdown(f"- {item}")
        k = f"_{chave}_arq_{dig}"
        arquivos = st.session_state.get(k)
        if arquivos is None:
            if st.button("Abrir os documentos", icon=":material/folder_open:", key=f"{chave}_abrir_{dig}"):
                with st.spinner("Baixando os documentos do Wix..."):
                    try:
                        st.session_state[k] = baixar(dig) or {}
                    except Exception as erro:
                        print(f"[conferir] documentos do Wix ({type(erro).__name__})")
                        st.session_state[k] = {}
                st.rerun()
        elif not any(arquivos.values()):
            st.warning("Não consegui abrir os documentos desta organização agora. Tente de novo.")
            if st.button("Tentar de novo", key=f"{chave}_denovo_{dig}"):
                st.session_state.pop(k, None)
                st.rerun()
        else:
            # estatuto e ata primeiro: é neles que ficam os carimbos a conferir
            documental._visualizar({g: arquivos.get(g, []) for g in ("estatuto", "ata", "cartao_cnpj")},
                                   f"{chave}{dig}")
        c = st.columns([2, 1], vertical_alignment="center")
        conferi = c[0].checkbox("Conferi no documento e está certo", key=f"{chave}_conferi_{dig}")
        if c[1].button("Aprovar", type="primary", icon=":material/check:", width="stretch",
                       key=f"{chave}_aprovar_{dig}", disabled=not conferi):
            reg = processo.registro(_calculo.estado(), dig)
            reg["doc_status"] = "aprovada"
            reg["doc_check"] = {kk: True for kk, _ in documental._TODAS}
            _calculo.salvar_estado()
            st.session_state.pop(k, None)
            msg = f"{nomes[dig]}: aprovada nos documentos. Já entra no Ranking com posição."
            st.session_state["_rk_msg"] = msg
            st.session_state["_doc_msg"] = msg
            st.rerun()
        st.caption("Se o documento não confere, abra a organização no quadro da tela Documentos para pedir "
                   "a correção.")
