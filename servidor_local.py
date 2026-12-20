from __future__ import annotations

import functools
import http.server
import socket
import socketserver
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
EDICOES_DIR = BASE_DIR / "edicoes"
PORTA = 8765


def obter_ip_local() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def main() -> None:
    EDICOES_DIR.mkdir(parents=True, exist_ok=True)
    ip = obter_ip_local()
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(EDICOES_DIR))
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("0.0.0.0", PORTA), handler) as httpd:
        print(f"=== Servidor do Matinal ativo ===")
        print(f"Pasta servida : {EDICOES_DIR}")
        print(f"URL na rede   : http://{ip}:{PORTA}/latest.json")
        print("Aguardando o KOReader no Kindle baixar a edição... (Ctrl+C para encerrar)")
        httpd.serve_forever()


if __name__ == "__main__":
    main()
