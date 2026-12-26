from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

from src.coletor import coletar_todas_fontes
from src.curador import EdicaoJornal, curar_edicao
from src.enviador import copiar_para_kindle_usb, enviar_para_kindle_email
from src.gerador_epub import gerar_epub

BASE_DIR = Path(__file__).resolve().parent
CONFIG_DIR = BASE_DIR / "config"
EDICOES_DIR = BASE_DIR / "edicoes"
HISTORICO_DIR = BASE_DIR / "historico"
ESTADO_FILE = HISTORICO_DIR / "estado.json"
PUBLICADOS_FILE = HISTORICO_DIR / "publicados.json"


def _carregar_publicados() -> tuple[list[dict[str, str]], set[str], set[str]]:
    """Carrega URLs e títulos já publicados nos últimos 45 dias para nunca repetir matérias."""
    HISTORICO_DIR.mkdir(parents=True, exist_ok=True)
    if not PUBLICADOS_FILE.exists():
        return [], set(), set()
    try:
        registros: list[dict[str, str]] = json.loads(PUBLICADOS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return [], set(), set()

    corte = (datetime.now(timezone.utc) - timedelta(days=45)).strftime("%Y-%m-%d")
    recentes = [r for r in registros if r.get("data", "") >= corte]
    urls = {r["url"].strip().rstrip("/") for r in recentes if r.get("url")}
    titulos = {r["titulo"].lower().strip() for r in recentes if r.get("titulo")}
    return recentes, urls, titulos


def _registrar_publicados(registros_atuais: list[dict[str, str]], edicao: EdicaoJornal) -> None:
    for sec in edicao.secoes:
        for mat in sec.materias:
            registros_atuais.append(
                {
                    "data": edicao.data_iso,
                    "secao": sec.id,
                    "titulo": mat.titulo.strip(),
                    "url": (mat.url or "").strip().rstrip("/"),
                }
            )
    PUBLICADOS_FILE.write_text(
        json.dumps(registros_atuais, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _proximo_numero_edicao() -> int:
    HISTORICO_DIR.mkdir(parents=True, exist_ok=True)
    if ESTADO_FILE.exists():
        dados = json.loads(ESTADO_FILE.read_text(encoding="utf-8"))
        return int(dados.get("ultima_edicao", 0)) + 1
    return 1


def _salvar_estado(numero_edicao: int, data_iso: str, arquivo_epub: Path) -> None:
    HISTORICO_DIR.mkdir(parents=True, exist_ok=True)
    estado = {
        "ultima_edicao": numero_edicao,
        "ultima_data": data_iso,
        "ultimo_epub": str(arquivo_epub.name),
    }
    ESTADO_FILE.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    load_dotenv(BASE_DIR / ".env")

    parser = argparse.ArgumentParser(description="Gera e envia o jornal matinal personalizado para o Kindle.")
    parser.add_argument(
        "--sem-envio",
        action="store_true",
        help="Apenas gera o EPUB localmente sem enviar por e-mail.",
    )
    parser.add_argument(
        "--copiar-usb",
        action="store_true",
        help="Copia o EPUB também para o Kindle se estiver conectado via USB (ideal para KOReader).",
    )
    args = parser.parse_args()

    nome_jornal = os.getenv("JORNAL_NOME", "Matinal de Niterói")
    numero_edicao = _proximo_numero_edicao()

    print(f"=== {nome_jornal} — Edição nº {numero_edicao} ===")
    print("1/4 Coletando feeds RSS configurados...")
    registros_pub, urls_pub, titulos_pub = _carregar_publicados()
    dados_rss = coletar_todas_fontes(
        CONFIG_DIR / "fontes.yaml",
        ja_publicados_urls=urls_pub,
        ja_publicados_titulos=titulos_pub,
    )
    total_itens = sum(len(s["itens"]) for s in dados_rss.values())
    print(f"-> {total_itens} itens inéditos coletados de {len(dados_rss)} seções.")

    print("2/4 Curando e redigindo a edição com Gemini...")
    edicao = curar_edicao(
        dados_rss=dados_rss,
        caminho_perfil=CONFIG_DIR / "perfil_editorial.md",
        numero_edicao=numero_edicao,
    )

    # Salva snapshot JSON para consulta/auditoria futura
    EDICOES_DIR.mkdir(parents=True, exist_ok=True)
    snapshot_json = EDICOES_DIR / f"jornal_{edicao.data_iso}_ed{numero_edicao}.json"
    snapshot_json.write_text(
        edicao.model_dump_json(indent=2),
        encoding="utf-8",
    )

    print("3/4 Gerando arquivo EPUB formatado para Kindle...")
    arquivo_epub = gerar_epub(
        edicao=edicao,
        pasta_saida=EDICOES_DIR,
        nome_jornal=nome_jornal,
        numero_edicao=numero_edicao,
    )
    print(f"-> EPUB gerado: {arquivo_epub}")

    _salvar_estado(numero_edicao, edicao.data_iso, arquivo_epub)
    _registrar_publicados(registros_pub, edicao)

    # Atualiza latest.json para o plugin matinal.koplugin no KOReader
    latest_meta = {
        "edicao": numero_edicao,
        "data": edicao.data_iso,
        "arquivo": arquivo_epub.name,
        "titulo": f"{nome_jornal} — {edicao.data_extenso}",
        "url": arquivo_epub.name,
    }
    (EDICOES_DIR / "latest.json").write_text(
        json.dumps(latest_meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("4/4 Entrega...")
    if args.copiar_usb:
        copiar_para_kindle_usb(arquivo_epub)

    if not args.sem_envio:
        enviar_para_kindle_email(arquivo_epub)
    else:
        print("-> Envio por e-mail pulado (--sem-envio).")

    print("\nConcluído! Depois de ler, rode `python avaliar.py` para melhorar a edição de amanhã.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
