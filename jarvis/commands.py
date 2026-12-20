"""Comandos da Fase 1. Função pura: recebe texto, devolve resposta.

Retorna (resposta, novo_modo_ou_None, encerrar).
"""
from datetime import datetime

from .greeting import saudacao
from .modes import detectar_modo

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
        "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]


def processar(texto, modo_atual, cfg, agora=None):
    agora = agora or datetime.now()
    t = (texto or "").strip().lower()
    trat = cfg.get("tratamento", "senhor")
    flash = modo_atual.nome == "flash"

    if not t:
        return ("Não ouvi nada, " + trat + ".", None, False)

    if any(p in t for p in ("encerrar", "desligar", "pode dormir", "tchau")):
        return (f"Até logo, {trat}. Fico por aqui se precisar.", None, True)

    if any(p in t for p in ("modo", "ativa", "ativar", "volta pro", "volta para")):
        novo = detectar_modo(t)
        if novo:
            if novo.nome == "flash":
                resp = f"Flash ativado, {trat}."
            elif novo.nome == "mega_brain":
                resp = (f"Mega Brain ativado, {trat}. Vou pensar com calma, "
                        "comparar alternativas e revisar antes de responder.")
            else:
                resp = (f"Beast ativado, {trat}. Vou dividir o objetivo em "
                        "etapas, executar e testar cada uma.")
            return (resp, novo, False)

    if "cheguei" in t:
        resp = saudacao(agora, trat) + " Que bom que chegou."
        if not flash:
            resp += (" Na próxima fase eu já emendo a música de fundo e o "
                     "briefing da agenda e dos e-mails importantes.")
        return (resp, None, False)

    if "hora" in t:
        return (f"São {agora:%H:%M}, {trat}.", None, False)

    if "dia" in t or "data" in t or "hoje" in t:
        resp = (f"Hoje é {DIAS[agora.weekday()]}, {agora.day} de "
                f"{MESES[agora.month - 1]} de {agora.year}, {trat}.")
        return (resp, None, False)

    if any(p in t for p in ("olá", "ola", "oi", "bom dia", "boa tarde", "boa noite")):
        resp = saudacao(agora, trat)
        if not flash:
            resp += " Como posso ajudar?"
        return (resp, None, False)

    if "quem é você" in t or "quem e voce" in t or "seu nome" in t:
        return (f"Sou o Jarvis, {trat}, seu assistente pessoal. "
                f"Estou no modo {modo_atual.rotulo}.", None, False)

    if flash:
        return (f"Ainda não sei fazer isso, {trat}.", None, False)
    return (f"Entendi, {trat}, mas esse comando entra nas próximas fases. "
            "Por enquanto eu saúdo, digo horas e data, troco de modo e "
            "reconheço quando o senhor chega.", None, False)
