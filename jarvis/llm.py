"""Cerebro do Jarvis: fila de APIs gratuitas com diagnostico seguro.

Versao: 20261220e
Ordem: Gemini -> Groq -> Gemini reserva -> OpenRouter.
As chaves ficam somente no .env e nunca sao impressas no terminal.
"""

import datetime
import json
import os
import pathlib
import re
import time
import urllib.error
import urllib.request

VERSAO = "20261220e"

# Modelos conferidos em 20/12/2026:
# - gemini-2.0-flash foi desligado.
# - llama-3.3-70b-versatile saiu do Groq gratuito em 16/08/2026.
# - O Groq tambem rejeita o User-Agent padrao do urllib com HTTP 403.
PROVEDORES = [
    {
        "nome": "gemini",
        "env": "GEMINI_API_KEY",
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "modelo": "gemini-3.5-flash-lite",
    },
    {
        "nome": "groq",
        "env": "GROQ_API_KEY",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "modelo": "openai/gpt-oss-120b",
    },
    {
        "nome": "groq-reserva",
        "env": "GROQ_API_KEY",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "modelo": "openai/gpt-oss-20b",
    },
    {
        "nome": "gemini-reserva",
        "env": "GEMINI_API_KEY",
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "modelo": "gemini-3.8-flash",
    },
    {
        "nome": "openrouter",
        "env": "OPENROUTER_API_KEY",
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "modelo": "openrouter/free",
    },
]

_bloqueado_ate = {}
_desativado_na_sessao = set()


def _arquivos_env():
    """Retorna os .env possiveis, com a pasta principal tendo prioridade."""
    aqui = pathlib.Path(__file__).resolve().parent
    candidatos = [
        aqui.parent / ".env",      # C:\...\jarvis\.env
        pathlib.Path.cwd() / ".env",
        aqui / ".env",             # reserva: C:\...\jarvis\jarvis\.env
    ]
    unicos = []
    vistos = set()
    for caminho in candidatos:
        chave = str(caminho).lower()
        if chave not in vistos:
            vistos.add(chave)
            unicos.append(caminho)
    return unicos


def _ler_env():
    """Le o .env a cada pergunta, entao trocar a chave nao exige reiniciar."""
    valores = {}
    for caminho in _arquivos_env():
        try:
            linhas = caminho.read_text(encoding="utf-8-sig", errors="ignore").splitlines()
        except OSError:
            continue
        for linha in linhas:
            texto = linha.strip()
            if not texto or texto.startswith("#") or "=" not in texto:
                continue
            if texto.lower().startswith("export "):
                texto = texto[7:].lstrip()
            nome, valor = texto.split("=", 1)
            nome = nome.strip().upper()
            valor = valor.strip().strip('"').strip("'").strip()
            if not nome or not valor or nome in valores:
                continue
            if valor.lower() in {"sua_chave_aqui", "chave_colada_aqui", "sua_chave"}:
                continue
            valores[nome] = valor
    return valores


def _chave(nome_env, valores_env):
    return valores_env.get(nome_env) or os.getenv(nome_env)


def _limpar_erro(texto, chave=None):
    """Resume o erro sem deixar nenhuma chave aparecer no terminal."""
    limpo = str(texto or "")
    if chave:
        limpo = limpo.replace(chave, "[chave oculta]")
    limpo = re.sub(r"gsk_[A-Za-z0-9_-]+", "[chave oculta]", limpo)
    limpo = re.sub(r"AIza[A-Za-z0-9_-]+", "[chave oculta]", limpo)
    limpo = re.sub(r"sk-or-v1-[A-Za-z0-9_-]+", "[chave oculta]", limpo)
    limpo = re.sub(r"\s+", " ", limpo).strip()
    return limpo[:240]


def _extrair_texto(dados):
    escolhas = dados.get("choices") or []
    if not escolhas:
        return ""
    conteudo = (escolhas[0].get("message") or {}).get("content")
    if isinstance(conteudo, str):
        return conteudo.strip()
    if isinstance(conteudo, list):
        partes = []
        for parte in conteudo:
            if isinstance(parte, dict) and isinstance(parte.get("text"), str):
                partes.append(parte["text"])
        return "".join(partes).strip()
    return ""


def _chamar(provedor, chave, pergunta, historico):
    mensagens = [
        {
            "role": "system",
            "content": (
                "Voce e o Jarvis, assistente pessoal do Gustavo. "
                "Responda em portugues brasileiro, em 1 a 3 frases curtas, "
                "sem markdown e sem lista. Chame-o de senhor as vezes. "
                "Seja interativo: as vezes termine com uma sugestao curta e "
                "util ou uma pergunta natural, variando sempre. Nao repita "
                "'como posso ajudar' nem 'em que posso ser util'. Traga "
                "assuntos e ideias novas, sem repetir sugestoes ou temas "
                "que ja apareceram na conversa, salvo se ele pedir. Nunca diga "
                "que abriu, enviou ou fez algo que voce nao fez de verdade."
            ),
        }
    ]
    for item in (historico or [])[-4:]:
        if (
            isinstance(item, dict)
            and item.get("role") in {"user", "assistant"}
            and isinstance(item.get("content"), str)
            and item["content"].strip()
        ):
            mensagens.append({"role": item["role"], "content": item["content"].strip()})
    mensagens.append({"role": "user", "content": pergunta})

    corpo = {
        "model": provedor["modelo"],
        "messages": mensagens,
        "max_tokens": 180,
    }
    if provedor["nome"].startswith(("gemini", "groq")):
        corpo["reasoning_effort"] = "low"

    requisicao = urllib.request.Request(
        provedor["url"],
        data=json.dumps(corpo).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {chave}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            # Sem isto, o Groq/Cloudflare devolve 403 para o Python-urllib.
            "User-Agent": "Jarvis/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(requisicao, timeout=7) as resposta:
        dados = json.load(resposta)
    texto = _extrair_texto(dados)
    if not texto:
        raise RuntimeError("a API respondeu, mas sem texto")
    return texto


def _segundos_bloqueio(erro, corpo):
    retry_after = erro.headers.get("Retry-After") if erro.headers else None
    try:
        return max(5, min(int(retry_after), 86400))
    except (TypeError, ValueError):
        pass
    texto = corpo.lower()
    if any(termo in texto for termo in ("per day", "daily", "quota", "resource_exhausted")):
        amanha = datetime.datetime.combine(
            datetime.date.today() + datetime.timedelta(days=1),
            datetime.time.min,
        )
        return max(60, int((amanha - datetime.datetime.now()).total_seconds()))
    return 60


def responder(pergunta, historico=None):
    valores_env = _ler_env()
    presentes = []
    for nome_env in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY"):
        presentes.append(f"{nome_env}={'sim' if _chave(nome_env, valores_env) else 'nao'}")
    print(f"[cerebro {VERSAO}] chaves encontradas: " + ", ".join(presentes), flush=True)

    agora = time.time()
    for provedor in PROVEDORES:
        rota = f"{provedor['nome']}:{provedor['modelo']}"
        chave = _chave(provedor["env"], valores_env)
        if not chave:
            print(f"[cerebro] {rota}: sem chave, pulando", flush=True)
            continue
        if rota in _desativado_na_sessao:
            print(f"[cerebro] {rota}: desativado nesta sessao apos erro anterior", flush=True)
            continue
        if _bloqueado_ate.get(rota, 0) > agora:
            restante = int(_bloqueado_ate[rota] - agora)
            print(f"[cerebro] {rota}: em limite, tenta de novo em {restante}s", flush=True)
            continue

        try:
            inicio = time.time()
            resposta = _chamar(provedor, chave, pergunta, historico)
            print(
                f"[cerebro] {rota}: respondeu em {time.time() - inicio:.1f}s",
                flush=True,
            )
            return resposta
        except urllib.error.HTTPError as erro:
            try:
                corpo = erro.read().decode("utf-8", errors="ignore")
            except Exception:
                corpo = ""
            print(
                f"[cerebro] {rota}: HTTP {erro.code} - {_limpar_erro(corpo, chave)}",
                flush=True,
            )
            if erro.code == 429:
                _bloqueado_ate[rota] = time.time() + _segundos_bloqueio(erro, corpo)
            elif erro.code in {400, 401, 403, 404}:
                _desativado_na_sessao.add(rota)
        except Exception as erro:
            print(
                f"[cerebro] {rota}: {type(erro).__name__} - {_limpar_erro(erro, chave)}",
                flush=True,
            )

    return "Estou sem cérebro no momento, senhor. Limite de todas as IAs ou sem chave configurada."


print(f"[cerebro {VERSAO}] llm.py carregado", flush=True)
