"""Sinal da rotina externa. Só transmite contagens e horários."""
import datetime as dt
import json

from regras import nuvem

CHAVE = "robo/leitura_diaria"
BR = dt.timezone(dt.timedelta(hours=-3))


def publicar(fase, **contagens):
    agora = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    dados = {"fase": fase, "quando": agora, **contagens}
    nuvem.gravar({CHAVE: json.dumps(dados)})
    nuvem.registrar("rotina_documental", dados)


def consultar():
    if not nuvem.ativo():
        return "warning", "Banco indisponível. Não foi possível verificar a rotina diária."
    try:
        return interpretar(json.loads(nuvem.ler(CHAVE) or "{}"))
    except Exception:
        return "error", "Não foi possível consultar o estado da rotina diária."


def interpretar(dados, agora=None):
    if not dados:
        return "warning", "Nenhuma execução registrada no monitor. Confira o agendador da rotina diária."
    hora = dt.datetime.fromisoformat(dados["quando"])
    idade = (agora or dt.datetime.now(dt.timezone.utc)) - hora
    fase = dados["fase"]
    prefixo = f"{hora.astimezone(BR):%d/%m às %Hh%M} · "
    if fase == "erro":
        return "error", prefixo + "Falha na rotina. Confira o histórico do agendador."
    if idade > dt.timedelta(hours=26):
        return "warning", prefixo + "Sem sinal há mais de 26 horas. Verifique o agendador."
    if fase in ("preparando", "fila") and idade > dt.timedelta(hours=3):
        return "warning", prefixo + "Execução sem confirmação de término. Verifique antes de repetir."
    if fase == "preparando":
        return "info", prefixo + "Consultando inscrições e documentos."
    if dados.get("erro_liberacao"):
        return "error", prefixo + "Não foi possível consultar a autorização de leitura."
    if dados.get("bloqueada"):
        return "warning", prefixo + "Leitura bloqueada pela configuração da equipe."
    if fase == "fila":
        return "info", prefixo + f"Fila preparada com {dados['pendentes']} organizações. Aguardando fechamento."
    if fase != "fim":
        return "warning", prefixo + "Etapa desconhecida."
    n = dados["pendentes"]
    return ("warning" if n else "success",
            prefixo + f"Resumo diário registrado · {dados['lidas']} leituras informadas · {n} na fila.")


def precisa_ler(reg, versao, exigir_ia):
    if reg.get("doc_status", "pendente") != "pendente":
        return False
    auto = reg.get("doc_auto") or {}
    if not auto:
        return True
    if auto.get("origem") != "wix":
        return False
    return auto.get("versao") != versao or (exigir_ia and not (reg.get("doc_leitura") or {}).get("leitura"))
