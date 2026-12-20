from __future__ import annotations

import os
import shutil
import smtplib
import string
from email.message import EmailMessage
from pathlib import Path


def enviar_para_kindle_email(arquivo_epub: Path) -> bool:
    """Envia o EPUB para o endereço @kindle.com via SMTP (Send to Kindle)."""
    kindle_email = os.getenv("KINDLE_EMAIL", "").strip()
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASSWORD", "").replace(" ", "").strip()

    if not (kindle_email and smtp_user and smtp_pass):
        print(
            "[aviso] Envio por e-mail ignorado: preencha KINDLE_EMAIL, SMTP_USER e SMTP_PASSWORD no .env."
        )
        return False

    msg = EmailMessage()
    msg["Subject"] = f"Jornal Matinal — {arquivo_epub.stem}"
    msg["From"] = smtp_user
    msg["To"] = kindle_email
    msg.set_content("Sua edição matinal personalizada chegou! Boa leitura no Kindle.")

    dados = arquivo_epub.read_bytes()
    msg.add_attachment(
        dados,
        maintype="application",
        subtype="epub+zip",
        filename=arquivo_epub.name,
    )

    with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
        server.starttls()
        server.login(smtp_user, smtp_pass)
        server.send_message(msg)

    print(f"-> EPUB enviado com sucesso para {kindle_email}!")
    return True


def detectar_kindle_usb() -> Path | None:
    """Detecta automaticamente se um Kindle está conectado via USB no Windows."""
    for letra in string.ascii_uppercase:
        raiz = Path(f"{letra}:/")
        if (raiz / "system" / "version.txt").exists() and (raiz / "documents").exists():
            return raiz
    return None


def copiar_para_kindle_usb(arquivo_epub: Path) -> Path | None:
    """Copia o EPUB diretamente para a pasta documents/Jornal no Kindle conectado via USB (ideal para KOReader)."""
    raiz = detectar_kindle_usb()
    if raiz is None:
        print("[aviso] Nenhum Kindle detectado via USB no momento.")
        return None

    destino_dir = raiz / "documents" / "Jornal"
    destino_dir.mkdir(parents=True, exist_ok=True)
    destino = destino_dir / arquivo_epub.name
    shutil.copy2(arquivo_epub, destino)
    print(f"-> EPUB copiado para o Kindle via USB: {destino}")
    return destino
