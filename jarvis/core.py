"""Jarvis Core: coordena ouvido, boca, modos e histórico."""
from . import history
from .commands import processar
from .greeting import saudacao
from .modes import MODOS
from .voice.speak import falar
import os, subprocess


class Jarvis:
    def __init__(self, cfg):
        self.cfg = cfg
        self.modo = MODOS.get(cfg.get("modo_inicial", "flash"), MODOS["flash"])

    def responder(self, comando):
        t=(comando or "").lower()
        if "modo" in t and any(x in t for x in ("qual","seu","está","esta","tá","ta")) and not any(x in t for x in ("flash","beast","mega","brain")):
            resposta=f"Estou no modo {self.modo.rotulo}, senhor."
            history.registrar(comando, resposta, self.modo.nome); falar(resposta, self.cfg); return False
        # Mãos (fase 2 inicial): abrir programas/sites conhecidos.
        if any(x in t for x in ("abre","abrir","abra","ambra","abri")):
            alvos=[("cron","Abrindo o Chrome, senhor.",lambda: os.startfile("chrome")),("vs code","Abrindo o VS Code, senhor.",lambda: subprocess.Popen(["code"],shell=True)),("visual studio","Abrindo o VS Code, senhor.",lambda: subprocess.Popen(["code"],shell=True)),("base0","Abrindo o BASE0, senhor.",lambda: os.startfile("https://base0-front.vercel.app")),("youtube music","Abrindo o YouTube Music, senhor.",lambda: os.startfile("https://music.youtube.com")),("gmail","Abrindo o Gmail, senhor.",lambda: os.startfile("https://mail.google.com"))]
            for nome,resp,acao in alvos:
                aliases={"cron":("chrome","cronho","crom","cron"),"vs code":("vs code","vscode","code"),"visual studio":("visual studio",),"base0":("base0","base zero","beis"),"youtube music":("youtube","iutub","tubiz","io2b","music","musica"),"gmail":("gmail","g meio","e-mail","email","e mail","meio")}
                if any(a in t for a in aliases.get(nome,(nome,))):
                    try: acao()
                    except Exception: resp="Não consegui abrir, senhor."
                    history.registrar(comando, resp, self.modo.nome); falar(resp, self.cfg); return False
        resposta, novo_modo, encerrar = processar(comando, self.modo, self.cfg)
        if novo_modo:
            self.modo = novo_modo
        history.registrar(comando, resposta, self.modo.nome)
        falar(resposta, self.cfg)
        return encerrar

    def acordar(self):
        falar(saudacao(tratamento=self.cfg.get("tratamento", "senhor"))
              + " Como posso ajudar?", self.cfg)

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
        print('Jarvis dormindo. Diga "Hey Jarvis" para acordar. Ctrl+C encerra.')
        while True:
            esperar_palavra(self.cfg)
            self.acordar()
            # Conversa contínua: não precisa repetir Hey Jarvis a cada frase.
            # Só volta a dormir quando ele disser pode dormir / encerrar.
            while True:
                comando = ouvir_comando(self.cfg)
                print("Você:", comando)
                if not comando:
                    continue
                if self.responder(comando):
                    print('Jarvis dormindo. Diga "Hey Jarvis" para acordar.')
                    break
