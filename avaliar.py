from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml
from dotenv import load_dotenv
from google import genai

BASE_DIR = Path(__file__).resolve().parent
PERFIL_PATH = BASE_DIR / "config" / "perfil_editorial.md"
FONTES_PATH = BASE_DIR / "config" / "fontes.yaml"
FEEDBACKS_PATH = BASE_DIR / "historico" / "feedbacks.jsonl"
ESTADO_PATH = BASE_DIR / "historico" / "estado.json"

BRT = timezone(timedelta(hours=-3))


def _adicionar_substack(url_substack: str, nome: str | None = None) -> None:
    url = url_substack.strip().rstrip("/")
    if not url.endswith("/feed"):
        url = f"{url}/feed"
    if not nome:
        slug = url.replace("https://", "").replace("http://", "").split(".")[0]
        nome = f"Substack - {slug.capitalize()}"

    cfg = yaml.safe_load(FONTES_PATH.read_text(encoding="utf-8"))
    feeds = cfg["secoes"]["cronicas_substack"]["feeds"]
    if any(f["url"] == url for f in feeds):
        print(f"-> Substack já estava cadastrado: {url}")
        return

    feeds.append({"nome": nome, "url": url})
    FONTES_PATH.write_text(
        yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    print(f"-> Novo Substack adicionado em fontes.yaml: {nome} ({url})")


def _atualizar_perfil_com_ia(nota: int, comentario: str) -> None:
    api_key = os.getenv("GEMINI_API_KEY")
    perfil_atual = PERFIL_PATH.read_text(encoding="utf-8")

    if not api_key:
        # Fallback sem API: anota direto no final do arquivo
        data_hoje = datetime.now(BRT).strftime("%Y-%m-%d")
        linha = f"\n- [{data_hoje}] (Nota {nota}/5): {comentario}\n"
        PERFIL_PATH.write_text(perfil_atual + linha, encoding="utf-8")
        print("-> Feedback anexado diretamente em config/perfil_editorial.md (sem GEMINI_API_KEY).")
        return

    model = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen")
    client = genai.Client(api_key=api_key, http_options={"retry_options": {"attempts": 1}})

    prompt = f"""Você mantém o arquivo `perfil_editorial.md` de um jornal matinal personalizado.
O leitor acabou de avaliar a edição de hoje e quer que a edição de amanhã incorpore esse aprendizado.

=== PERFIL EDITORIAL ATUAL ===
{perfil_atual}

=== NOVO FEEDBACK DO LEITOR ===
- Nota geral: {nota}/5
- Comentário: {comentario}

=== TAREFA ===
Retorne o arquivo Markdown COMPLETO atualizado de `perfil_editorial.md`.
Regras:
1. Preserve a estrutura geral e as seções obrigatórias (a menos que o leitor peça explicitamente para mudar algo).
2. Incorpore o novo aprendizado de forma clara, acionável e concisa na seção `## Preferências Aprendidas com Feedbacks` (removendo a linha de placeholder inicial se ainda existir, e consolidando regras antigas se o leitor mudou de ideia).
3. Retorne APENAS o conteúdo Markdown do arquivo, sem blocos ```markdown``` em volta."""

    modelos = [model] + [m for m in ("gemini-4-hydrogen", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite") if m != model]
    interaction = None
    for m in modelos:
        try:
            interaction = client.interactions.create(model=m, input=prompt)
            break
        except Exception as exc:
            if any(c in str(exc) for c in ("503", "429", "service_unavailable", "high demand")):
                continue
            raise
    if interaction is None:
        raise RuntimeError("Nenhum modelo Gemini disponível no momento.")
    novo_perfil = (interaction.output_text or "").strip()
    if novo_perfil.startswith("```"):
        linhas = novo_perfil.splitlines()
        novo_perfil = "\n".join(linhas[1:-1] if linhas[-1].startswith("```") else linhas[1:])

    if novo_perfil:
        PERFIL_PATH.write_text(novo_perfil + "\n", encoding="utf-8")
        print("-> config/perfil_editorial.md atualizado inteligentemente pela IA!")


def main() -> int:
    load_dotenv(BASE_DIR / ".env")

    parser = argparse.ArgumentParser(description="Avalia a edição de hoje e evolui o perfil editorial do jornal.")
    parser.add_argument("--nota", type=int, choices=[1, 2, 3, 4, 5], help="Nota de 1 a 5 para a edição")
    parser.add_argument("--comentario", type=str, help="O que gostou, o que faltou ou o que mudar amanhã")
    parser.add_argument("--adicionar-substack", type=str, help="URL de um Substack para adicionar às fontes")
    parser.add_argument("--nome-substack", type=str, help="Nome opcional do Substack")
    args = parser.parse_args()

    if args.adicionar_substack:
        _adicionar_substack(args.adicionar_substack, args.nome_substack)

    nota = args.nota
    comentario = args.comentario

    if nota is None and comentario is None and not args.adicionar_substack:
        print("=== Avaliação da Edição do Jornal ===")
        while True:
            try:
                nota = int(input("Nota geral de 1 a 5: ").strip())
                if 1 <= nota <= 5:
                    break
            except ValueError:
                pass
            print("Digite um número de 1 a 5.")

        comentario = input(
            "O que você gostou, o que faltou ou o que quer mudar para amanhã?\n> "
        ).strip()

        novo_sub = input(
            "Quer adicionar algum Substack novo? (cole a URL ou aperte Enter para pular): "
        ).strip()
        if novo_sub:
            _adicionar_substack(novo_sub)

    if comentario:
        nota_final = nota or 4
        FEEDBACKS_PATH.parent.mkdir(parents=True, exist_ok=True)
        edicao_num = None
        if ESTADO_PATH.exists():
            edicao_num = json.loads(ESTADO_PATH.read_text(encoding="utf-8")).get("ultima_edicao")

        registro = {
            "timestamp": datetime.now(BRT).isoformat(),
            "edicao": edicao_num,
            "nota": nota_final,
            "comentario": comentario,
        }
        with FEEDBACKS_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")

        _atualizar_perfil_com_ia(nota_final, comentario)
        print("-> Feedback salvo em historico/feedbacks.jsonl. A edição de amanhã já vai refletir suas mudanças!")

    return 0


if __name__ == "__main__":
    sys.exit(main())
