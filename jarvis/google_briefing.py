"""Resumo somente leitura de Gmail + Google Agenda para o Jarvis.

Versão: 20261220e
Token fica em token.json na pasta principal do Jarvis. Nunca vai para o Git.
"""

import datetime
import pathlib

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/calendar.readonly",
]
PASTA_PRINCIPAL = pathlib.Path(__file__).resolve().parent.parent
TOKEN = PASTA_PRINCIPAL / "token.json"
FUSO = datetime.timezone(datetime.timedelta(hours=-3), "America/Sao_Paulo")


def _credenciais():
    if not TOKEN.exists():
        return None
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        TOKEN.write_text(creds.to_json(), encoding="utf-8")
    return creds if creds and creds.valid else None


def conectado():
    try:
        return _credenciais() is not None
    except Exception:
        return False


def _resumo_emails(creds):
    from googleapiclient.discovery import build

    servico = build("gmail", "v1", credentials=creds, cache_discovery=False)
    busca = (
        "is:unread newer_than:3d "
        "-category:promotions -category:social"
    )
    resultado = (
        servico.users()
        .messages()
        .list(userId="me", q=busca, maxResults=15)
        .execute()
    )
    mensagens = resultado.get("messages") or []
    if not mensagens:
        return "Sem e-mail importante novo."
    itens = []
    vistos = {}
    for mensagem in mensagens:
        detalhe = (
            servico.users()
            .messages()
            .get(
                userId="me",
                id=mensagem["id"],
                format="metadata",
                metadataHeaders=["From", "Subject"],
            )
            .execute()
        )
        cabecalhos = {
            h.get("name", "").lower(): h.get("value", "")
            for h in (detalhe.get("payload") or {}).get("headers") or []
        }
        remetente = cabecalhos.get("from", "remetente desconhecido").split("<")[0].strip()
        assunto = cabecalhos.get("subject", "sem assunto").strip()
        chave = (remetente.lower(), assunto.lower())
        vistos[chave] = vistos.get(chave, 0) + 1
        if vistos[chave] == 1:
            itens.append((remetente, assunto, chave))
    falados = []
    for remetente, assunto, chave in itens[:2]:
        n = vistos[chave]
        assunto = assunto[:48].rstrip() + ("..." if len(assunto) > 48 else "")
        falados.append(f"{assunto}, de {remetente}" + (f", {n} vezes" if n > 1 else ""))
    resto = len(itens) - len(falados)
    texto = "E-mails: " + "; ".join(falados) + "."
    if resto > 0:
        texto += f" E mais {resto}."
    return texto


def _resumo_agenda(creds):
    from googleapiclient.discovery import build

    servico = build("calendar", "v3", credentials=creds, cache_discovery=False)
    agora = datetime.datetime.now(FUSO)
    inicio = agora.replace(hour=0, minute=0, second=0, microsecond=0)
    fim = inicio + datetime.timedelta(days=7)
    resultado = (
        servico.events()
        .list(
            calendarId="primary",
            timeMin=inicio.isoformat(),
            timeMax=fim.isoformat(),
            maxResults=10,
            singleEvents=True,
            orderBy="startTime",
        )
        .execute()
    )
    eventos = resultado.get("items") or []
    if not eventos:
        return "Agenda livre nos próximos dias."
    itens = []
    for evento in eventos:
        inicio_evento = (evento.get("start") or {}).get("dateTime")
        titulo = evento.get("summary") or "compromisso sem título"
        if inicio_evento:
            hora = datetime.datetime.fromisoformat(
                inicio_evento.replace("Z", "+00:00")
            ).astimezone(FUSO)
            dia = "hoje" if hora.date() == agora.date() else hora.strftime("%d/%m")
            itens.append(f"{titulo}, {dia} às {hora:%H:%M}")
        else:
            itens.append(f"o dia todo, {titulo}")
    return "Próximo compromisso: " + itens[0] + "."


def resumo_texto():
    """Texto falado do resumo, ou None se ainda não conectou."""
    try:
        creds = _credenciais()
    except Exception as erro:
        print(f"[google] token inválido: {type(erro).__name__}", flush=True)
        return None
    if creds is None:
        return None
    partes = []
    try:
        partes.append(_resumo_agenda(creds))
    except Exception as erro:
        print(f"[google] agenda falhou: {type(erro).__name__}", flush=True)
        partes.append("Não consegui ler sua agenda agora.")
    try:
        partes.append(_resumo_emails(creds))
    except Exception as erro:
        print(f"[google] gmail falhou: {type(erro).__name__}", flush=True)
        partes.append("Não consegui ler seus e-mails agora.")
    return " ".join(partes)


def buscar_email(termo):
    """Procura um e-mail específico e devolve resumo curto falado."""
    try:
        creds = _credenciais()
        if creds is None:
            return None
        from googleapiclient.discovery import build
        servico = build("gmail", "v1", credentials=creds, cache_discovery=False)
        resultado = servico.users().messages().list(userId="me", q=termo, maxResults=1).execute()
        mensagens = resultado.get("messages") or []
        if not mensagens:
            return f"Não achei e-mail sobre {termo}, senhor."
        detalhe = servico.users().messages().get(userId="me", id=mensagens[0]["id"], format="metadata", metadataHeaders=["From", "Subject"]).execute()
        cab = {h.get("name","").lower(): h.get("value","") for h in (detalhe.get("payload") or {}).get("headers") or []}
        remetente = cab.get("from","").split("<")[0].strip()
        assunto = cab.get("subject","sem assunto").strip()
        trecho = (detalhe.get("snippet") or "").strip()
        return f"De {remetente}: {assunto}. {trecho[:220]}"
    except Exception as erro:
        print(f"[google] buscar email falhou: {type(erro).__name__}", flush=True)
        return "Não consegui procurar esse e-mail agora, senhor."

def enviar_email(para, assunto, corpo):
    try:
        creds=_credenciais()
        if creds is None: return False
        import base64
        from email.message import EmailMessage
        from googleapiclient.discovery import build
        msg=EmailMessage(); msg["To"]=para; msg["Subject"]=assunto; msg.set_content(corpo)
        raw=base64.urlsafe_b64encode(msg.as_bytes()).decode()
        servico=build("gmail","v1",credentials=creds,cache_discovery=False)
        servico.users().messages().send(userId="me",body={"raw":raw}).execute()
        return True
    except Exception as erro:
        print(f"[google] enviar falhou: {type(erro).__name__}",flush=True); return False
