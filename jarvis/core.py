"""Jarvis Core: coordena ouvido, boca, modos e histórico.

Versão: 20261220v
Correções: encontra o chrome.exe mesmo fora do PATH e responde clima
antes do comando local de data.
"""

import json
import os
import re
import shutil
import subprocess
import unicodedata
import urllib.parse
import urllib.request
import webbrowser

from . import history
from .commands import processar
from .greeting import saudacao
from .modes import MODOS
from .voice.speak import falar

try:
    from .llm import responder as cerebro
except Exception:
    cerebro = None

VERSAO = "20261220v"
print(f"[core {VERSAO}] core.py carregado", flush=True)


def _normalizar(texto):
    texto = unicodedata.normalize("NFKD", (texto or "").lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto).strip(" .!?")


def _chrome_exe():
    """Encontra o Chrome mesmo quando 'chrome' não está no PATH."""
    encontrado = shutil.which("chrome") or shutil.which("chrome.exe")
    if encontrado:
        return encontrado

    candidatos = []
    for variavel in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData"):
        base = os.environ.get(variavel)
        if base:
            candidatos.append(os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"))
    for caminho in candidatos:
        if os.path.isfile(caminho):
            return caminho

    try:
        import winreg

        for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(
                    raiz,
                    r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe",
                ) as chave:
                    caminho = winreg.QueryValue(chave, None)
                if caminho and os.path.isfile(caminho):
                    return caminho
            except OSError:
                continue
    except ImportError:
        pass
    return None


def _abrir_no_chrome(url=None):
    chrome = _chrome_exe()
    if chrome:
        comando = [chrome] + ([url] if url else [])
        subprocess.Popen(comando)
        return True
    if url:
        return bool(webbrowser.open(url))
    return False


def _abrir_vscode():
    code = shutil.which("code") or shutil.which("code.cmd")
    if code:
        subprocess.Popen([code], shell=code.lower().endswith(".cmd"))
        return True
    local = os.environ.get("LocalAppData")
    if local:
        caminho = os.path.join(local, "Programs", "Microsoft VS Code", "Code.exe")
        if os.path.isfile(caminho):
            subprocess.Popen([caminho])
            return True
    return False


def _abrir_programa_windows(executaveis, pastas=()):
    """Abre programa do Windows pelo PATH, App Paths ou pastas padrão."""
    for exe in executaveis:
        encontrado = shutil.which(exe)
        if encontrado:
            subprocess.Popen([encontrado])
            return True
    try:
        import winreg

        for exe in executaveis:
            for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                try:
                    with winreg.OpenKey(
                        raiz,
                        rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}",
                    ) as chave:
                        caminho = winreg.QueryValue(chave, None)
                    if caminho and os.path.isfile(caminho):
                        subprocess.Popen([caminho])
                        return True
                except OSError:
                    continue
    except ImportError:
        pass
    for variavel in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData", "SystemRoot"):
        base = os.environ.get(variavel)
        if not base:
            continue
        for pasta in pastas:
            for exe in executaveis:
                caminho = os.path.join(base, pasta, exe) if pasta else os.path.join(base, exe)
                if os.path.isfile(caminho):
                    subprocess.Popen([caminho])
                    return True
    return False


def _abrir_office(exe):
    return _abrir_programa_windows(
        [exe],
        (
            os.path.join("Microsoft Office", "root", "Office16"),
            os.path.join("Microsoft Office", "Office16"),
            os.path.join("Microsoft Office", "root", "Office15"),
        ),
    )


_CODIGOS_CLIMA = {
    0: "com céu limpo",
    1: "com céu predominantemente limpo",
    2: "parcialmente nublado",
    3: "nublado",
    45: "com neblina",
    48: "com neblina",
    51: "com garoa fraca",
    53: "com garoa",
    55: "com garoa forte",
    61: "com chuva fraca",
    63: "com chuva",
    65: "com chuva forte",
    80: "com pancadas de chuva fracas",
    81: "com pancadas de chuva",
    82: "com pancadas de chuva fortes",
    95: "com trovoada",
    96: "com trovoada e granizo",
    99: "com trovoada e granizo forte",
}


def _get_json(url):
    requisicao = urllib.request.Request(url, headers={"User-Agent": "Jarvis/1.0"})
    with urllib.request.urlopen(requisicao, timeout=10) as resposta:
        return json.load(resposta)


def _cidade_do_comando(texto_norm):
    achado = re.search(r"\b(?:em|de|para)\s+([a-z ]+)$", texto_norm)
    if not achado:
        return "São Paulo"
    cidade = achado.group(1)
    for remover in (" hoje", " agora", " por favor", " senhor"):
        cidade = cidade.replace(remover, "")
    cidade = cidade.strip()
    return cidade or "São Paulo"


def _clima(comando):
    cidade_busca = _cidade_do_comando(_normalizar(comando))
    try:
        busca = urllib.parse.urlencode(
            {"name": cidade_busca, "count": 1, "language": "pt", "format": "json"}
        )
        lugares = _get_json("https://geocoding-api.open-meteo.com/v1/search?" + busca)
        resultados = lugares.get("results") or []
        if not resultados:
            return f"Não encontrei a cidade {cidade_busca}, senhor."
        lugar = resultados[0]
        parametros = urllib.parse.urlencode(
            {
                "latitude": lugar["latitude"],
                "longitude": lugar["longitude"],
                "current": (
                    "temperature_2m,apparent_temperature,relative_humidity_2m,"
                    "weather_code,wind_speed_10m"
                ),
                "timezone": "auto",
            }
        )
        dados = _get_json("https://api.open-meteo.com/v1/forecast?" + parametros)
        atual = dados["current"]
        cidade = lugar.get("name") or cidade_busca
        condicao = _CODIGOS_CLIMA.get(atual.get("weather_code"), "condição variável")
        temperatura = round(atual["temperature_2m"])
        sensacao = round(atual["apparent_temperature"])
        umidade = round(atual["relative_humidity_2m"])
        vento = round(atual["wind_speed_10m"])
        return (
            f"Em {cidade} está {temperatura} graus, senhor, com sensação de "
            f"{sensacao}. Agora está {condicao}, umidade de {umidade} por cento "
            f"e vento de {vento} quilômetros por hora."
        )
    except Exception as erro:
        print(f"[core] clima falhou: {type(erro).__name__} - {erro}", flush=True)
        return "Não consegui consultar o clima agora, senhor."


def _volume_windows(acao, nivel=None):
    """Volume de verdade via Core Audio do Windows (pycaw)."""
    try:
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        dispositivos = AudioUtilities.GetSpeakers()
        volume = getattr(dispositivos, "EndpointVolume", None)
        if volume is None:
            interface = dispositivos.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            volume = interface.QueryInterface(IAudioEndpointVolume)
        atual = volume.GetMasterVolumeLevelScalar()
        if acao == "definir":
            volume.SetMasterVolumeLevelScalar(max(0.0, min(1.0, nivel)), None)
            volume.SetMute(0, None)
        elif acao == "aumentar":
            volume.SetMasterVolumeLevelScalar(min(1.0, atual + 0.1), None)
            volume.SetMute(0, None)
        elif acao == "abaixar":
            volume.SetMasterVolumeLevelScalar(max(0.0, atual - 0.1), None)
        elif acao == "mudo":
            volume.SetMute(1, None)
        elif acao == "desmutar":
            volume.SetMute(0, None)
        return True
    except Exception as erro:
        print(f"[core] volume falhou: {type(erro).__name__} - {erro}", flush=True)
        return False


class Jarvis:
    def __init__(self, cfg):
        self.cfg = cfg
        self.email_pendente=None
        self.modo = MODOS.get(cfg.get("modo_inicial", "flash"), MODOS["flash"])

    def _falar_e_registrar(self, comando, resposta):
        history.registrar(comando, resposta, self.modo.nome)
        falar(resposta, self.cfg)
        return False


    def _falar_resumo_google(self):
        """Resumo privado falado com voz local, sem mandar texto para nuvem."""
        try:
            from .google_briefing import resumo_texto

            resumo = resumo_texto()
        except Exception as erro:
            print(f"[core] resumo google falhou: {type(erro).__name__}", flush=True)
            resumo = None
        cfg_local = dict(self.cfg)
        cfg_local["voz"] = "piper"
        if resumo:
            falar(resumo, cfg_local)
        else:
            falar(
                "Gmail e agenda ainda não estão conectados, senhor. "
                "Rode o conectar google uma vez para eu resumir.",
                cfg_local,
            )

    def responder(self, comando, janela_aberta=False):
        texto = _normalizar(comando)

        # Ruído curto de fundo ("e", "a") não vira conversa com o cérebro.
        if len(texto) <= 2 and texto not in {"oi", "sim", "nao"}:
            return "ignorar"

        # Só responde quando chamado pelo nome. Conversa de fundo sem
        # "Jarvis" é ignorada. Para desligar: "exigir_jarvis": false.
        if self.cfg.get("exigir_jarvis", True) and not janela_aberta:
            nomes = ("jarvis", "jardis", "gerves", "jarves", "jarbis", "jardes", "jervis", "javi", "jardos", "jarma", "arvis", "arbis", "ja arvis", "ja arbis", "diarves", "diarvis", "charvis")
            if not any(nome in texto for nome in nomes) and "cheguei" not in texto:
                print("[core] ignorado: sem chamar Jarvis", flush=True)
                return "ignorar"

        if any(x in texto for x in ("dormir", "desligar", "desliga", "pode dormir")):
            self._falar_e_registrar(
                comando,
                "Desligando, senhor. Para me ligar de novo, é só falar Hey Jarvis.",
            )
            return True

        if "volume" in texto or "mudo" in texto or "mutar" in texto:
            import ctypes

            def tecla(codigo, vezes=1):
                for _ in range(vezes):
                    ctypes.windll.user32.keybd_event(codigo, 0, 0, 0)
                    ctypes.windll.user32.keybd_event(codigo, 0, 2, 0)

            try:
                numeros={"vinte":20,"trinta":30,"quarenta":40,"cinquenta":50,"sessenta":60,"setenta":70,"oitenta":80,"itenta":80,"noventa":90}
                achado=re.search(r"\b(\d{1,3})\b",texto)
                nivel=None
                if achado and int(achado.group(1))<=100: nivel=int(achado.group(1))/100
                else:
                    for palavra,valor in numeros.items():
                        if palavra in texto: nivel=valor/100
                if nivel is not None and any(x in texto for x in ("volume","para","coloca","poe")):
                    ok=_volume_windows("definir",nivel)
                    resposta=f"Volume em {int(nivel*100)} por cento, senhor." if ok else "Não consegui mexer no volume, senhor."
                elif any(x in texto for x in ("abaixa", "abaixar", "abaixe", "abacha", "diminui", "diminuir", "baixo")):
                    ok = _volume_windows("abaixar")
                    resposta = "Volume abaixado, senhor." if ok else "Não consegui mexer no volume, senhor."
                elif any(x in texto for x in ("aumenta", "aumentar", "aumente", "almenta", "almentar", "almente", "eu mente", "alto", "sobe", "subir")):
                    ok = _volume_windows("aumentar")
                    resposta = "Volume aumentado, senhor." if ok else "Não consegui mexer no volume, senhor."
                elif any(x in texto for x in ("tira", "tirar", "volta", "voltar", "desmuta")):
                    ok = _volume_windows("desmutar")
                    resposta = "Som de volta, senhor." if ok else "Não consegui mexer no volume, senhor."
                elif re.search(r"\b100\b|maximo|no talo", texto):
                    ok = _volume_windows("definir", 1.0)
                    resposta = "Volume no máximo, senhor." if ok else "Não consegui mexer no volume, senhor."
                elif re.search(r"\b0\b|zero", texto):
                    ok = _volume_windows("definir", 0.0)
                    resposta = "Volume zerado, senhor." if ok else "Não consegui mexer no volume, senhor."
                elif "mudo" in texto or "mutar" in texto or "silencio" in texto:
                    ok = _volume_windows("mudo")
                    resposta = "Mudo ativado, senhor." if ok else "Não consegui mexer no volume, senhor."
                else:
                    resposta = "Quer que eu aumente ou abaixe o volume, senhor?"
            except Exception:
                resposta = "Não consegui mexer no volume, senhor."
            return self._falar_e_registrar(comando, resposta)

        if "musica" in texto and any(
            x in texto
            for x in ("coloca", "colasse", "colocasse", "toca", "poe", "abre", "quero")
        ):
            try:
                abriu = _abrir_no_chrome("https://music.youtube.com")
            except Exception:
                abriu = False
            resposta = (
                "Colocando música para o senhor."
                if abriu
                else "Não consegui abrir o YouTube Music, senhor."
            )
            return self._falar_e_registrar(comando, resposta)

        if "cheguei" in texto:
            url_musica = self.cfg.get(
                "musica_cheguei_url",
                "https://music.youtube.com/watch?v=pAgnJDJN4VA",
            )
            nome_musica = self.cfg.get("musica_cheguei_nome", "Back in Black, do AC/DC")
            saudacao_texto = saudacao(tratamento=self.cfg.get("tratamento", "senhor"))
            resposta = f"{saudacao_texto}"
            history.registrar(comando, resposta, self.modo.nome)
            falar(resposta, self.cfg)
            try:
                _abrir_no_chrome(url_musica)
            except Exception as erro:
                print(f"[core] musica cheguei falhou: {erro}", flush=True)
            self._falar_resumo_google()
            return False

        if self.email_pendente:
            pendente=self.email_pendente; self.email_pendente=None
            if any(x in texto for x in ("sim","confirma","pode enviar","envia")):
                from .google_briefing import enviar_email
                ok=enviar_email(*pendente)
                return self._falar_e_registrar(comando,"E-mail enviado, senhor." if ok else "Não consegui enviar, senhor. Rode o conectar google de novo.")
            return self._falar_e_registrar(comando,"Envio cancelado, senhor.")
        if re.search(r"(envia\w*|encaminha\w*|manda\w*|cria\w*).{0,40}e-?mail para (mim|eu mesmo|voce mesmo)",texto):
            self.email_pendente=("gustavopaulodejesus797@gmail.com","Teste do Jarvis","Senhor, este e-mail foi enviado pelo Jarvis com sua confirmação.")
            return self._falar_e_registrar(comando,"Vou enviar um e-mail de teste para você mesmo. Confirma, senhor?")
        envio=re.search(r"envia(?:r)? e-?mail para (\S+@\S+) assunto (.+?) mensagem (.+)$",texto)
        if envio:
            self.email_pendente=(envio.group(1),envio.group(2).strip(),envio.group(3).strip())
            return self._falar_e_registrar(comando,f"Vou enviar para {envio.group(1)}, assunto {envio.group(2)}. Confirma, senhor?")
        if texto.startswith(("jarvis digita","digita ","jarvis escreve","escreve ")):
            conteudo=comando.split(" ",2)[-1] if texto.startswith("jarvis") else comando.split(" ",1)[-1]
            try:
                import pyautogui; pyautogui.write(conteudo,interval=0.02); resposta="Digitado, senhor."
            except Exception: resposta="Instale o pyautogui para eu digitar, senhor."
            return self._falar_e_registrar(comando,resposta)
        if "aperta enter" in texto or "pressiona enter" in texto:
            try:
                import pyautogui; pyautogui.press("enter"); resposta="Enter apertado, senhor."
            except Exception: resposta="Instale o pyautogui para eu usar o teclado, senhor."
            return self._falar_e_registrar(comando,resposta)
        if "clica no meio" in texto or "clique no meio" in texto:
            try:
                import pyautogui; largura,altura=pyautogui.size(); pyautogui.click(largura//2,altura//2); resposta="Cliquei no meio da tela, senhor."
            except Exception: resposta="Instale o pyautogui para eu usar o mouse, senhor."
            return self._falar_e_registrar(comando,resposta)
        busca_email = re.search(r"(?:olhe|olha|veja|procura|busca).{0,20}e-?mail (?:de|do|da|sobre) (.+)$", texto)
        if busca_email:
            try:
                from .google_briefing import buscar_email
                resposta = buscar_email(busca_email.group(1).strip()) or "Gmail ainda não conectado, senhor."
            except Exception:
                resposta = "Não consegui procurar esse e-mail agora, senhor."
            cfg_local = dict(self.cfg); cfg_local["voz"] = "piper"
            history.registrar(comando, resposta, self.modo.nome)
            falar(resposta, cfg_local)
            return False

        if any(
            termo in texto
            for termo in (
                "resumo do dia", "meus emails", "meus e-mails", "minha agenda",
                "agenda de hoje", "ultimo email", "ultimo e-mail", "ultima email",
                "ver meu email", "olhe minha agenda", "olha minha agenda",
                "olhe na minha agenda", "proximo compromisso", "proximos compromissos",
                "qual meu compromisso", "compromisso de hoje", "o que tenho hoje",
            )
        ) and not any(x in texto for x in ("abre", "abrir", "abra")):
            self._falar_resumo_google()
            return False

        if "bloco de notas" in texto or "fuginotas" in texto:
            try:
                abriu = _abrir_programa_windows(["notepad.exe"], ("System32", ""))
            except Exception:
                abriu = False
            resposta = (
                "Abrindo o Bloco de Notas, senhor."
                if abriu
                else "Não consegui encontrar o Bloco de Notas, senhor."
            )
            return self._falar_e_registrar(comando, resposta)

        if "modo" in texto and any(
            x in texto for x in ("qual", "seu", "esta", "ta")
        ) and not any(x in texto for x in ("flash", "beast", "mega", "brain")):
            return self._falar_e_registrar(
                comando, f"Estou no modo {self.modo.rotulo}, senhor."
            )

        # Clima antes dos comandos locais: "temperatura hoje" não é pergunta de data.
        if any(
            termo in texto
            for termo in (
                "temperatura",
                "clima",
                "previsao do tempo",
                "como esta o tempo",
                "vai chover",
                "esta chovendo",
                "umidade",
            )
        ):
            return self._falar_e_registrar(comando, _clima(comando))

        # Mãos: abrir programas/sites conhecidos. Sites específicos antes do Chrome.
        if any(x in texto for x in ("abre", "abrir", "abra", "ambra", "abri")):
            alvos = [
                (
                    ("youtube music", "music", "musica", "tu meusica", "iotubi musica"),
                    "Abrindo o YouTube Music, senhor.",
                    lambda: _abrir_no_chrome("https://music.youtube.com"),
                ),
                (
                    ("youtube", "iutub", "tubiz", "io2b", "iotubi", "eu tubo", "o tubo"),
                    "Abrindo o YouTube, senhor.",
                    lambda: _abrir_no_chrome("https://www.youtube.com"),
                ),
                (
                    ("whatsapp", "whats", "zap"),
                    "Abrindo o WhatsApp, senhor.",
                    lambda: _abrir_no_chrome("https://web.whatsapp.com"),
                ),
                (
                    ("gmail", "g meio", "e-mail", "email", "e mail", "meio"),
                    "Abrindo o Gmail, senhor.",
                    lambda: _abrir_no_chrome("https://mail.google.com"),
                ),
                (
                    ("base0", "base zero", "beis"),
                    "Abrindo o BASE0, senhor.",
                    lambda: _abrir_no_chrome("https://base0-front.vercel.app"),
                ),
                (
                    ("vs code", "vscode", "visual studio"),
                    "Abrindo o VS Code, senhor.",
                    _abrir_vscode,
                ),
                (
                    ("excel", "exel", "ecel", "planilha"),
                    "Abrindo o Excel, senhor.",
                    lambda: _abrir_office("EXCEL.EXE"),
                ),
                (
                    ("word", "uordi", "documento"),
                    "Abrindo o Word, senhor.",
                    lambda: _abrir_office("WINWORD.EXE"),
                ),
                (
                    ("powerpoint", "power point", "apresentacao"),
                    "Abrindo o PowerPoint, senhor.",
                    lambda: _abrir_office("POWERPNT.EXE"),
                ),
                (
                    ("outlook",),
                    "Abrindo o Outlook, senhor.",
                    lambda: _abrir_office("OUTLOOK.EXE"),
                ),
                (
                    ("bloco de notas", "notepad"),
                    "Abrindo o Bloco de Notas, senhor.",
                    lambda: _abrir_programa_windows(["notepad.exe"], ("System32", "")),
                ),
                (
                    ("calculadora", "calc"),
                    "Abrindo a Calculadora, senhor.",
                    lambda: _abrir_programa_windows(["calc.exe"], ("System32", "")),
                ),
                (
                    ("explorador", "arquivos", "pasta"),
                    "Abrindo o Explorador de Arquivos, senhor.",
                    lambda: _abrir_programa_windows(["explorer.exe"], ("",)),
                ),
                (
                    ("spotify",),
                    "Abrindo o Spotify, senhor.",
                    lambda: _abrir_programa_windows(
                        ["Spotify.exe"],
                        (os.path.join("Spotify"), os.path.join("Programs", "Spotify")),
                    ),
                ),
                (
                    ("chrome", "cronho", "crom", "cron", "crome", "cromi"),
                    "Abrindo o Chrome, senhor.",
                    lambda: _abrir_no_chrome(),
                ),
            ]
            for aliases, resposta, acao in alvos:
                if any(alias in texto for alias in aliases):
                    try:
                        if not acao():
                            resposta = "Não consegui encontrar esse programa, senhor."
                    except Exception as erro:
                        print(f"[core] abrir falhou: {type(erro).__name__} - {erro}", flush=True)
                        resposta = "Não consegui abrir, senhor."
                    return self._falar_e_registrar(comando, resposta)
            # Pedido de abrir algo desconhecido não vai para o cérebro fingir
            # que abriu. Melhor admitir e aprender o programa depois.
            return self._falar_e_registrar(
                comando,
                "Ainda não sei abrir esse programa, senhor. "
                "Me fala o nome certinho que eu aprendo.",
            )

        resposta, novo_modo, encerrar = processar(comando, self.modo, self.cfg)
        if cerebro and ("Ainda não sei" in resposta or "próximas fases" in resposta):
            resposta = cerebro(comando)
        if novo_modo:
            self.modo = novo_modo
        history.registrar(comando, resposta, self.modo.nome)
        falar(resposta, self.cfg)
        return encerrar

    def acordar(self):
        falar(
            saudacao(tratamento=self.cfg.get("tratamento", "senhor"))
            + " Estou pronto para o que precisar.",
            self.cfg,
        )

    def rodar_texto(self):
        """Modo de teste sem microfone: digite o comando e aperte Enter."""
        self.acordar()
        while True:
            try:
                comando = input("Você: ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if self.responder(comando):
                break

    def rodar_voz(self):
        from .voice.listen import ouvir_comando
        from .voice.wake import esperar_palavra

        import socket
        self._trava = socket.socket()
        try:
            self._trava.bind(("127.0.0.1", 48765))
        except OSError:
            print("[core] Jarvis já está rodando em outro terminal. Feche o outro.")
            return
        def estado(nome):
            try:
                import json,pathlib
                (pathlib.Path(__file__).resolve().parents[1]/"estado_jarvis.json").write_text(json.dumps({"estado":nome}),encoding="utf-8")
            except Exception: pass
        print('Jarvis desligado. Fale "Hey Jarvis" ou clique LIGAR na tela. Ctrl+C encerra.')
        while True:
            estado("desligado")
            esperar_palavra(self.cfg)
            estado("ouvindo")
            self.acordar()
            print('[core] Jarvis ligado. Chame só "Jarvis". Para desligar: "Jarvis, dormir".')
            import time

            ultima_resposta = 0.0
            janela = float(self.cfg.get("janela_conversa_segundos", 0))
            while True:
                estado("ouvindo")
                comando = ouvir_comando(self.cfg)
                try:
                    import pathlib
                    arq=pathlib.Path(__file__).resolve().parents[1]/"comando_tela.txt"
                    if arq.exists() and arq.read_text(encoding="utf-8").strip()=="dormir":
                        arq.unlink(); estado("desligado"); break
                except Exception: pass
                estado("pensando")
                print("Você:", comando)
                if not comando:
                    continue
                janela_aberta = (time.time() - ultima_resposta) <= janela
                resultado = self.responder(comando, janela_aberta=janela_aberta)
                if resultado == "ignorar":
                    continue
                ultima_resposta = time.time()
                if resultado:
                    print('Jarvis desligado. Fale "Hey Jarvis" para ligar.')
                    break
