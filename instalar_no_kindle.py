from __future__ import annotations

import shutil
import sys
from pathlib import Path

from src.enviador import detectar_kindle_usb

BASE_DIR = Path(__file__).resolve().parent
PLUGIN_ORIGEM = BASE_DIR / "kindle_plugin" / "matinal.koplugin"


def main() -> int:
    raiz = detectar_kindle_usb()
    if raiz is None:
        print("Nenhum Kindle detectado via USB. Conecte o cabo USB e tente novamente.")
        return 1

    plugins_dir = raiz / "koreader" / "plugins"
    if not plugins_dir.exists():
        print(
            f"Pasta {plugins_dir} não encontrada! "
            "Verifique se o KOReader já foi instalado no Kindle (digite `;kpm install koreader` na busca do Kindle)."
        )
        return 1

    destino = plugins_dir / "matinal.koplugin"
    if destino.exists():
        shutil.rmtree(destino)
    shutil.copytree(PLUGIN_ORIGEM, destino)

    (raiz / "documents" / "Jornal").mkdir(parents=True, exist_ok=True)
    print(f"Plugin instalado com sucesso em: {destino}")
    print(f"Pasta do jornal pronta em: {raiz / 'documents' / 'Jornal'}")
    print("\nAgora ejete o Kindle com segurança, abra o KOReader com o Wi-Fi ligado:")
    print("- Ele baixa e abre a edição de hoje automaticamente ao iniciar!")
    print("- Ou vá no menu superior -> Ferramentas -> Mais ferramentas -> 'Baixar Matinal de Hoje'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
