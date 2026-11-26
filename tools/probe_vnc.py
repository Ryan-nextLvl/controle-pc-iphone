"""Testa o caminho VNC local: captura a tela e, se pedido, envia atalhos.

uv run python tools/probe_vnc.py            captura depois de 20 s -> tela.png
uv run python tools/probe_vnc.py --teclas   testa Win+R e Win+L
uv run python tools/probe_vnc.py --camera   abre o app Câmera e captura
"""
import os
import sys
import time
from getpass import getpass

from vncdotool import api

WAIT = 20


def main() -> None:
    client = api.connect("127.0.0.1::5900", password=getpass("Senha do VNC: "), timeout=60)
    try:
        if "--teclas" in sys.argv:
            print("Em 5 s: abre o Executar (Win+R), fecha e bloqueia o PC (Win+L).")
            time.sleep(5)
            client.keyPress("super-r")
            time.sleep(3)
            client.keyPress("esc")
            time.sleep(1)
            client.keyPress("super-l")
        elif "--camera" in sys.argv:
            print("Abrindo a Câmera; não clique em nada por 15 s.")
            os.startfile("microsoft.windows.camera:")
            time.sleep(15)
            client.captureScreen("tela.png")
            print("Salvo em tela.png")
        else:
            print(f"Capturando em {WAIT} s. Bloqueie o PC (Win+L) ou abra a Câmera.")
            time.sleep(WAIT)
            client.captureScreen("tela.png")
            print("Salvo em tela.png")
    finally:
        client.disconnect()
        api.shutdown()


if __name__ == "__main__":
    main()
