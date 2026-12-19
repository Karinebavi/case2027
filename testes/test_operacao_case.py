import datetime as dt

import pandas as pd
import pytest

from regras import base_dados, cnpj, monitor, nuvem, processo, liberacao
from telas import _calculo


def test_reenvios_nao_alternam():
    envios = pd.DataFrame([dict(id_envio=h, cnpj="11222333000181", data_envio="2026-11-21 " + h)
                           for h in ["09:00", "18:00"]])
    base = envios.tail(1)
    base.attrs["versao_base"] = "original"
    for _ in range(4):
        base, _, _ = base_dados.acumular(base, envios[~envios.id_envio.isin(base.id_envio)])
        assert base.id_envio.tolist() == ["18:00"]
        assert base.attrs["versao_base"] == "original"


def test_colisao_cnpj(monkeypatch):
    base = pd.DataFrame([dict(id_envio="A", cnpj="11222333000181"), dict(id_envio="B", cnpj="123")])
    monkeypatch.setattr(base_dados, "carregar", lambda: base)
    monkeypatch.setattr(base_dados, "salvar", lambda df: pytest.fail("não pode gravar"))
    with pytest.raises(ValueError, match="já utilizado"):
        cnpj.corrigir("B", "11222333000181", "teste")


def test_falha_de_calculo_interrompe_classificacao(monkeypatch):
    monkeypatch.setattr(_calculo, "_externos", lambda: 1 / 0)
    monkeypatch.setattr(_calculo.st, "error", lambda *a: None)
    monkeypatch.setattr(_calculo.st, "stop", lambda: None)
    with pytest.raises(RuntimeError, match="suspensa"):
        _calculo._docs(None)


def test_erro_liberacao_diferente_de_bloqueio(monkeypatch):
    monkeypatch.setattr(nuvem, "ativo", lambda: True)
    monkeypatch.setattr(nuvem, "ler", lambda k: '{"liberada":"false"}')
    assert not liberacao.liberada()
    assert liberacao.estado()["erro"]


def test_conflito_processo(monkeypatch):
    monkeypatch.setattr(nuvem, "ativo", lambda: True)
    monkeypatch.setattr(nuvem, "_robo", lambda: True)
    monkeypatch.setattr(nuvem, "ler_versao", lambda k: ('{"novo":1}', "agora"))
    monkeypatch.setattr(nuvem, "gravar_versao", lambda *a: pytest.fail("sobrescrita"))
    with pytest.raises(nuvem.Conflito):
        processo.salvar({"A": {}}, ["A"], anteriores={"A": "{}"})


def test_monitor_separa_falha_atraso_e_fim():
    agora = dt.datetime.now(dt.timezone.utc)
    dado = dict(fase="fim", lidas=3, pendentes=0, quando=agora.isoformat())
    assert monitor.interpretar(dado, agora)[0] == "success"
    assert monitor.interpretar(dado, agora + dt.timedelta(hours=27))[0] == "warning"
    assert monitor.interpretar(dict(dado, fase="erro"), agora)[0] == "error"
    assert monitor.interpretar({}, agora)[0] == "warning"


def test_fila_respeita_decisao_e_origem():
    reg = dict(doc_auto=dict(origem="wix", versao="1"), doc_leitura={"leitura": {"ok": True}})
    assert not monitor.precisa_ler(reg, "1", True)
    assert monitor.precisa_ler(reg, "2", True)
    assert not monitor.precisa_ler(dict(reg, doc_status="aprovada"), "2", True)
    assert not monitor.precisa_ler(dict(doc_auto={"origem": "manual"}), "2", True)


def test_ocr_nao_substitui_analise():
    from telas import documental
    reg = {"doc_leitura": {"leitura": {"cartao": {}}}}
    with pytest.raises(ValueError, match="OCR"):
        documental._guardar(reg, ({}, {}), {}, "wix", "id", "v2")
    assert reg == {"doc_leitura": {"leitura": {"cartao": {}}}}
