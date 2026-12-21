r"""Conecta Gmail + Google Agenda ao Jarvis, somente leitura.

Coloque na pasta principal do Jarvis, junto de credentials.json, e rode:
    .\.venv\Scripts\python.exe conectar_google.py
"""

import pathlib

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/calendar.readonly",
]
PASTA = pathlib.Path(__file__).resolve().parent
CREDENCIAIS = PASTA / "credentials.json"
TOKEN = PASTA / "token.json"


def main():
    if not CREDENCIAIS.exists():
        print("Falta o credentials.json nesta pasta:")
        print(PASTA)
        print("Baixe no Google Cloud Console: cliente OAuth do tipo App para computador.")
        return

    from google_auth_oauthlib.flow import InstalledAppFlow

    fluxo = InstalledAppFlow.from_client_secrets_file(str(CREDENCIAIS), SCOPES)
    print("Abrindo o navegador para você autorizar, só leitura...")
    creds = fluxo.run_local_server(port=0)
    TOKEN.write_text(creds.to_json(), encoding="utf-8")
    print("Pronto: Gmail e agenda conectados, somente leitura.")
    print("Token salvo localmente. Não envie token.json nem credentials.json para o Git.")


if __name__ == "__main__":
    main()
