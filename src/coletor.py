from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import feedparser
import httpx
import trafilatura
import yaml
from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _limpar_html_linha(texto: str, max_chars: int = 450) -> str:
    if not texto:
        return ""
    soup = BeautifulSoup(texto, "html.parser")
    limpo = " ".join(soup.get_text(" ").split())
    if len(limpo) > max_chars:
        limpo = limpo[:max_chars].rsplit(" ", 1)[0] + "..."
    return limpo


def _quebrar_bloco_longo(texto: str, alvo_chars: int = 480) -> list[str]:
    """Quebra blocos muito longos sem parágrafos (comuns no RSS do ge) em parágrafos legíveis no Kindle."""
    if len(texto) <= alvo_chars * 1.4:
        return [texto]
    import re
    frases = re.split(r"(?<=[.!?])\s+", texto)
    resultado: list[str] = []
    atual: list[str] = []
    tam = 0
    for f in frases:
        atual.append(f)
        tam += len(f) + 1
        if tam >= alvo_chars:
            resultado.append(" ".join(atual).strip())
            atual = []
            tam = 0
    if atual:
        resultado.append(" ".join(atual).strip())
    return resultado


def _extrair_paragrafos_html(html_bruto: str) -> list[str]:
    """Extrai parágrafos reais limpos de um HTML (ex: content:encoded do RSS)."""
    if not html_bruto:
        return []
    soup = BeautifulSoup(html_bruto, "html.parser")
    for tag in soup(["script", "style", "noscript", "iframe", "figure"]):
        tag.decompose()
    for br in soup.find_all("br"):
        br.replace_with("\n")

    paragrafos: list[str] = []
    for p in soup.find_all(["p", "blockquote"]):
        for sub in p.get_text("\n").split("\n"):
            txt = " ".join(sub.split())
            if len(txt) >= 35:
                paragrafos.extend(_quebrar_bloco_longo(txt))

    if not paragrafos:
        for sub in soup.get_text("\n").split("\n"):
            txt = " ".join(sub.split())
            if len(txt) >= 35:
                paragrafos.extend(_quebrar_bloco_longo(txt))

    return paragrafos


def _parse_data(entry: Any) -> datetime | None:
    for campo in ("published", "updated"):
        val = entry.get(campo)
        if val:
            try:
                dt = parsedate_to_datetime(val)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc)
            except Exception:
                pass
    for campo in ("published_parsed", "updated_parsed"):
        val = entry.get(campo)
        if val:
            try:
                return datetime(*val[:6], tzinfo=timezone.utc)
            except Exception:
                pass
    return None


def _coletar_um_feed(
    secao_id: str,
    feed_cfg: dict[str, str],
    limite_itens: int = 8,
    janela_horas: int = 72,
) -> tuple[str, list[dict[str, Any]], str | None]:
    nome = feed_cfg["nome"]
    url = feed_cfg["url"]
    agora = datetime.now(timezone.utc)
    corte = agora - timedelta(hours=janela_horas)

    try:
        with httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=12.0,
            follow_redirects=True,
        ) as client:
            resp = client.get(url)
            resp.raise_for_status()
            parsed = feedparser.parse(resp.text)
    except Exception as exc:
        return secao_id, [], f"[aviso] Falha ao ler {nome} ({url}): {exc}"

    itens_recentes: list[dict[str, Any]] = []
    itens_fallback: list[dict[str, Any]] = []

    for entry in parsed.entries[: limite_itens * 2]:
        titulo = _limpar_html_linha(entry.get("title", ""), max_chars=240)
        if not titulo:
            continue
        link = entry.get("link", "")
        autor = _limpar_html_linha(entry.get("author", ""), max_chars=100)

        content_html = ""
        if entry.get("content"):
            content_html = entry.get("content")[0].get("value", "")
        summary_html = entry.get("summary") or entry.get("description") or ""

        # Preserva o texto real mais completo presente no próprio RSS
        html_melhor = content_html if len(content_html) >= len(summary_html) else summary_html
        paragrafos_rss = _extrair_paragrafos_html(html_melhor)
        resumo = _limpar_html_linha(summary_html or content_html, max_chars=420)

        dt = _parse_data(entry)
        item: dict[str, Any] = {
            "fonte": nome,
            "autor": autor,
            "titulo": titulo,
            "resumo": resumo,
            "paragrafos_rss": paragrafos_rss,
            "url": link,
            "data": dt.strftime("%Y-%m-%d %H:%M UTC") if dt else "sem data",
        }
        if dt is None or dt >= corte:
            itens_recentes.append(item)
        else:
            itens_fallback.append(item)

    selecionados = itens_recentes[:limite_itens]
    if not selecionados:
        selecionados = itens_fallback[: min(4, limite_itens)]

    return secao_id, selecionados, None


def coletar_todas_fontes(caminho_yaml: Path) -> dict[str, dict[str, Any]]:
    cfg = yaml.safe_load(caminho_yaml.read_text(encoding="utf-8"))
    secoes_cfg: dict[str, Any] = cfg.get("secoes", {})

    resultado: dict[str, dict[str, Any]] = {
        sec_id: {"nome": sec_data["nome"], "itens": []}
        for sec_id, sec_data in secoes_cfg.items()
    }

    tarefas = []
    with ThreadPoolExecutor(max_workers=10) as pool:
        for sec_id, sec_data in secoes_cfg.items():
            janela = 168 if sec_id in ("cronicas_substack", "politica") else 48
            for feed_cfg in sec_data.get("feeds", []):
                tarefas.append(
                    pool.submit(_coletar_um_feed, sec_id, feed_cfg, 8, janela)
                )

        for fut in as_completed(tarefas):
            sec_id, itens, erro = fut.result()
            if erro:
                print(erro, flush=True)
            else:
                resultado[sec_id]["itens"].extend(itens)

    # Deduplicar por título normalizado e atribuir ID único a cada matéria real
    for sec_id, dados in resultado.items():
        vistos: set[str] = set()
        unicos = []
        for item in dados["itens"]:
            chave = item["titulo"].lower().strip()
            if chave not in vistos:
                vistos.add(chave)
                item["id"] = f"{sec_id}_{len(unicos)}"
                unicos.append(item)
        dados["itens"] = unicos

    return resultado


def extrair_texto_real_artigo(item: dict[str, Any], max_paragrafos: int = 18) -> list[str]:
    """
    Obtém os parágrafos REAIS publicados pelo veículo/autor:
    1) Usa o texto completo do próprio RSS quando já vier na íntegra (Substack, ICL, Piauí, etc.)
    2) Caso contrário, baixa a página original e extrai com trafilatura.
    3) Se houver paywall ou bloqueio, usa o trecho real disponível no RSS (nunca texto inventado).
    """
    parags_rss: list[str] = item.get("paragrafos_rss") or []
    chars_rss = sum(len(p) for p in parags_rss)

    # Se o RSS já trouxe o texto completo (>= 900 caracteres), usamos direto!
    if chars_rss >= 900:
        return parags_rss[:max_paragrafos]

    url = (item.get("url") or "").strip()
    if url and "news.google.com" not in url:
        try:
            with httpx.Client(
                headers={"User-Agent": USER_AGENT},
                timeout=14.0,
                follow_redirects=True,
            ) as client:
                resp = client.get(url)
                if resp.status_code == 200 and resp.text:
                    extraido = trafilatura.extract(
                        resp.text,
                        include_comments=False,
                        include_tables=False,
                        no_fallback=False,
                    )
                    if extraido:
                        parags_web = [
                            p.strip()
                            for p in extraido.split("\n")
                            if len(p.strip()) >= 35
                        ]
                        if sum(len(p) for p in parags_web) > chars_rss:
                            return parags_web[:max_paragrafos]
        except Exception:
            pass

    if parags_rss:
        return parags_rss[:max_paragrafos]
    if item.get("resumo"):
        return [item["resumo"]]
    return ["(Trecho completo indisponível via RSS; consulte o link original acima.)"]


def enriquecer_artigos_selecionados(itens: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Extrai em paralelo o texto real de todas as matérias escolhidas pela curadoria."""
    mapa: dict[str, list[str]] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = {pool.submit(extrair_texto_real_artigo, it): it["id"] for it in itens}
        for fut in as_completed(futs):
            item_id = futs[fut]
            try:
                mapa[item_id] = fut.result()
            except Exception:
                mapa[item_id] = []
    return mapa
