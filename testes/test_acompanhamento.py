# -*- coding: utf-8 -*-
"""Ponte para o Sistema de Acompanhamento: só as selecionadas vão, sem nada da entrevista."""
import pandas as pd

from regras import acompanhamento as ac


def _sel():
    return pd.DataFrame([
        {"Entidade": "Clube Alfa", "CNPJ": "12.345.678/0001-90", "dig": "12345678000190", "Cidade": "Ipatinga",
         "UF": "MG", "Região": "Sudeste", "Posição": 1, "Nota": 58.0, "Fase": "Selecionada"},
        {"Entidade": "Instituto Reserva", "CNPJ": "98765432000155", "dig": "98765432000155", "Cidade": "Belém",
         "UF": "PA", "Região": "Norte", "Posição": 19, "Nota": 40.0, "Fase": "Aprovada (reserva)"},
    ])


BASE = {"12345678000190": {"nome_entidade": "Clube Alfa", "email": "  ", "email_institucional": "Alfa@Gmail.com",
                           "instagram": "@alfa", "modalidades": "Futsal", "whatsapp": "31999999999",
                           "cpf_presidente": "000.000.000-00"}}
ESTADO = {"12345678000190": {"entrevista_mentor": "Rafael", "entrevista_relato": "relato interno",
                             "entrevista_parecer": {"x": 1}, "doc_status": "aprovada",
                             "doc_auto": {"resultado": "APTO", "data": "08/12/2026", "arquivos": ["est.pdf"]},
                             "doc_check": {"est_cartorio": True}}}


def test_so_selecionadas_vao():
    lista = ac.montar_lista(_sel(), BASE, ESTADO)
    assert [x["cnpj"] for x in lista] == ["12345678000190"]


def test_campos_da_entidade_e_email():
    x = ac.montar_lista(_sel(), BASE, ESTADO)[0]
    assert x["nome"] == "Clube Alfa" and x["uf"] == "MG" and x["mentor"] == "Rafael"
    assert x["email"] == "alfa@gmail.com"  # cai no institucional quando o do responsável está vazio
    assert x["ficha"]["instagram"] == "@alfa" and x["modalidade"] == "Futsal"
    assert x["ficha"]["documental"]["resultado"] == "APTO"
    assert x["ficha"]["selecao"]["posicao"] == 1


def test_nada_da_entrevista_nem_campo_fora_da_lista():
    texto = str(ac.montar_lista(_sel(), BASE, ESTADO))
    assert "relato interno" not in texto and "entrevista_parecer" not in texto
    assert "000.000.000-00" not in texto


def test_assinatura_muda_quando_muda_algo():
    a = ac.montar_lista(_sel(), BASE, ESTADO)
    b = ac.montar_lista(_sel(), BASE, {**ESTADO, "12345678000190": {**ESTADO["12345678000190"],
                                                                     "entrevista_mentor": "Anne"}})
    assert ac.assinatura(a) == ac.assinatura(ac.montar_lista(_sel(), BASE, ESTADO))
    assert ac.assinatura(a) != ac.assinatura(b)


def test_desligada_sem_secrets(monkeypatch):
    monkeypatch.delenv("ACOMPANHAMENTO_URL", raising=False)
    monkeypatch.delenv("ACOMPANHAMENTO_CHAVE", raising=False)
    assert ac.ativo() is False
    assert ac.sincronizar(_sel(), pd.DataFrame(), {}) is None


def test_nome_do_arquivo_no_storage():
    assert ac._nome_arquivo("estatuto", 1, "Estatuto Social.PDF") == "estatuto_1.pdf"
    assert ac._nome_arquivo("ata", 2, "ata sem extensao") == "ata_2.pdf"
    assert ac._nome_arquivo("ata", 1, "../../x.exe;rm") == "ata_1.pdf"


# ---------------------------------------------------------------- formato do envio (Pydantic)
def test_validar_aceita_a_lista_montada_sem_perder_nada():
    lista = ac.montar_lista(_sel(), BASE, ESTADO)
    validas, recusadas = ac.validar(lista)
    assert recusadas == [] and len(validas) == 1
    x = validas[0]
    assert x["ficha"]["instagram"] == "@alfa"  # campos da inscrição continuam na ficha
    assert x["ficha"]["documental"]["resultado"] == "APTO"
    assert x["ficha"]["selecao"] == {"posicao": 1, "nota": 58.0, "regiao": "Sudeste"}


def test_validar_recusa_sem_cnpj_ou_sem_nome_e_diz_o_motivo():
    boa = ac.montar_lista(_sel(), BASE, ESTADO)[0]
    ruins = [{**boa, "cnpj": "1234"}, {**boa, "nome": " "}]
    validas, recusadas = ac.validar([boa, *ruins])
    assert [v["cnpj"] for v in validas] == ["12345678000190"]
    assert [r["motivo"] for r in recusadas] == ["CNPJ incompleto", "sem nome"]
    assert recusadas[1]["nome"] == "(sem nome)"


def test_validar_limpa_uf_e_email_fora_do_padrao_sem_barrar():
    boa = ac.montar_lista(_sel(), BASE, ESTADO)[0]
    validas, recusadas = ac.validar([{**boa, "uf": "mg ", "email": "sem-arroba"},
                                     {**boa, "cnpj": "11111111000111", "uf": "Minas"}])
    assert recusadas == []
    assert validas[0]["uf"] == "MG" and validas[0]["email"] == ""
    assert validas[1]["uf"] == ""


def test_validar_barra_campo_desconhecido():
    boa = ac.montar_lista(_sel(), BASE, ESTADO)[0]
    _, recusadas = ac.validar([{**boa, "entrevista_relato": "interno"}])
    assert recusadas and "entrevista_relato" in recusadas[0]["motivo"]
