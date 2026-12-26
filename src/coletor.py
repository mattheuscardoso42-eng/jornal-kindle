from __future__ import annotations

import re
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

# Padrões de chamadas de outras matérias, CTAs de sites e legendas de foto sem imagem
_PADROES_RUIDO = re.compile(
    r"^("
    r"\+\s+|"
    r"leia\s+(tamb[eé]m|mais)\b|"
    r"veja\s+(tamb[eé]m|mais)\b|"
    r"saiba\s+mais\b|"
    r"confira\s+(tamb[eé]m|mais|a\s+lista|os\s+detalhes)?\s*:|"
    r"assista\s*:|"
    r"ou[çc]a\s*:|"
    r"adicione\s+o\s+ge\b|"
    r"siga\s+o\s+|"
    r"entre\s+no\s+canal\b|"
    r"receba\s+(as\s+)?not[ií]cias\b|"
    r"inscreva-se\b|"
    r"assine\s+(o|a|j[aá]|agora)\b|"
    r"clique\s+aqui\b|"
    r"compartilhe\b|"
    r"foto\s*:|"
    r"cr[eé]dito\s*:|"
    r"reprodu[çc][aã]o\s*[:/]"
    r")",
    re.IGNORECASE,
)

_PADRAO_LEGENDA_FOTO = re.compile(r"\s+[—–-]\s*Foto\s*:", re.IGNORECASE)

_CLASSES_RUIDO = (
    "related",
    "leia-mais",
    "leia-tambem",
    "read-more",
    "saiba-mais",
    "newsletter",
    "subscribe",
    "share",
    "social",
    "banner",
    "ad-",
    "promo",
    "mc-side-item",
    "content-media__description",
    "wall-paywall",
)


def _normalizar_espacos(texto: str) -> str:
    txt = " ".join(texto.split())
    # Remove espaço indevido antes de pontuação (ex: "Vasco , que" -> "Vasco, que")
    txt = re.sub(r"\s+([,.;:!?])", r"\1", txt)
    txt = re.sub(r"([(\[“«])\s+", r"\1", txt)
    txt = re.sub(r"\s+([)\]”»])", r"\1", txt)
    return txt.strip()


def _eh_paragrafo_ruido(texto: str) -> bool:
    t = texto.strip()
    if len(t) < 30:
        return True
    if _PADROES_RUIDO.search(t):
        return True
    if _PADRAO_LEGENDA_FOTO.search(t) and len(t) < 220:
        return True
    return False


def _limpar_html_linha(texto: str, max_chars: int = 450) -> str:
    if not texto:
        return ""
    soup = BeautifulSoup(texto, "html.parser")
    limpo = _normalizar_espacos(soup.get_text(" "))
    if len(limpo) > max_chars:
        limpo = limpo[:max_chars].rsplit(" ", 1)[0] + "..."
    return limpo


def _quebrar_bloco_longo(texto: str, alvo_chars: int = 480) -> list[str]:
    """Quebra blocos muito longos sem parágrafos (comuns no RSS do ge) em parágrafos legíveis no Kindle."""
    if len(texto) <= alvo_chars * 1.4:
        return [texto]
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


def _remover_blocos_ruido_soup(soup: BeautifulSoup) -> None:
    """Remove elementos de navegação, relacionados, figuras/legendas e banners antes da extração."""
    for tag in soup(["script", "style", "noscript", "iframe", "figure", "figcaption", "aside", "nav", "footer", "form"]):
        tag.decompose()

    for el in list(soup.find_all(True)):
        if not getattr(el, "attrs", None):
            continue
        classes = " ".join(el.get("class") or []).lower()
        el_id = (el.get("id") or "").lower()
        alvo = f"{classes} {el_id}"
        if any(c in alvo for c in _CLASSES_RUIDO):
            el.decompose()


def _eh_paragrafo_so_link(tag: Any, texto_limpo: str) -> bool:
    """Detecta parágrafos que são apenas uma chamada/link para outra matéria."""
    if not texto_limpo:
        return True
    links = tag.find_all("a")
    if not links:
        return False
    texto_links = " ".join(_normalizar_espacos(a.get_text(" ")) for a in links)
    # Se quase todo o parágrafo (>= 85%) for link e não for um bloco longo de texto, é chamada de outra matéria
    if len(texto_limpo) < 220 and (len(texto_links) / max(len(texto_limpo), 1)) >= 0.85:
        return True
    return False


def _extrair_paragrafos_html(html_bruto: str) -> list[str]:
    """Extrai parágrafos reais limpos de um HTML preservando TODAS as palavras dentro de tags inline."""
    if not html_bruto:
        return []
    soup = BeautifulSoup(html_bruto, "html.parser")
    _remover_blocos_ruido_soup(soup)

    for br in soup.find_all("br"):
        br.replace_with(" __BR__ ")

    paragrafos: list[str] = []
    blocos = soup.find_all(["p", "blockquote"])

    if blocos:
        for p in blocos:
            # IMPORTANTE: usar separador " " (nunca "\n") para não quebrar palavras em <a>, <strong>, <em>!
            bruto = p.get_text(" ")
            texto_inteiro = _normalizar_espacos(bruto.replace("__BR__", " "))
            if _eh_paragrafo_so_link(p, texto_inteiro):
                continue
            for parte in bruto.split("__BR__"):
                txt = _normalizar_espacos(parte)
                if not _eh_paragrafo_ruido(txt):
                    paragrafos.extend(_quebrar_bloco_longo(txt))
    else:
        bruto = soup.get_text(" ")
        for parte in bruto.split("__BR__"):
            txt = _normalizar_espacos(parte)
            if not _eh_paragrafo_ruido(txt):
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


def coletar_todas_fontes(
    caminho_yaml: Path,
    ja_publicados_urls: set[str] | None = None,
    ja_publicados_titulos: set[str] | None = None,
) -> dict[str, dict[str, Any]]:
    cfg = yaml.safe_load(caminho_yaml.read_text(encoding="utf-8"))
    secoes_cfg: dict[str, Any] = cfg.get("secoes", {})
    urls_vistas = ja_publicados_urls or set()
    titulos_vistos = ja_publicados_titulos or set()

    resultado: dict[str, dict[str, Any]] = {
        sec_id: {"nome": sec_data["nome"], "itens": []}
        for sec_id, sec_data in secoes_cfg.items()
    }

    tarefas = []
    with ThreadPoolExecutor(max_workers=10) as pool:
        for sec_id, sec_data in secoes_cfg.items():
            # Substacks/crônicas são semanais: olhamos até 30 dias para sempre achar textos inéditos
            if sec_id == "cronicas_substack":
                janela, limite = 720, 15
            elif sec_id in ("politica", "juridico", "tecnologia"):
                janela, limite = 168, 12
            else:
                janela, limite = 72, 10
            for feed_cfg in sec_data.get("feeds", []):
                tarefas.append(
                    pool.submit(_coletar_um_feed, sec_id, feed_cfg, limite, janela)
                )

        for fut in as_completed(tarefas):
            sec_id, itens, erro = fut.result()
            if erro:
                print(erro, flush=True)
            else:
                resultado[sec_id]["itens"].extend(itens)

    ignorados = 0
    for sec_id, dados in resultado.items():
        vistos: set[str] = set()
        unicos = []
        for item in dados["itens"]:
            chave_titulo = item["titulo"].lower().strip()
            chave_url = (item.get("url") or "").strip().rstrip("/")
            # Pula matérias que já saíram em edições anteriores (exceto agenda esportiva do dia)
            if sec_id != "agenda_esportiva" and (
                chave_titulo in titulos_vistos or (chave_url and chave_url in urls_vistas)
            ):
                ignorados += 1
                continue
            if chave_titulo not in vistos:
                vistos.add(chave_titulo)
                item["id"] = f"{sec_id}_{len(unicos)}"
                unicos.append(item)
        dados["itens"] = unicos

    if ignorados:
        print(f"-> {ignorados} matérias já publicadas em edições anteriores foram filtradas.", flush=True)

    return resultado


def _pre_limpar_pagina_web(html_pagina: str) -> str:
    """Remove blocos de 'Leia também', legendas de foto e parágrafos que são só links antes do trafilatura."""
    soup = BeautifulSoup(html_pagina, "html.parser")
    _remover_blocos_ruido_soup(soup)
    for p in list(soup.find_all("p")):
        txt = _normalizar_espacos(p.get_text(" "))
        if _eh_paragrafo_so_link(p, txt) or _PADROES_RUIDO.search(txt):
            p.decompose()
    return str(soup)


def extrair_texto_real_artigo(item: dict[str, Any], max_paragrafos: int = 18) -> list[str]:
    """
    Obtém os parágrafos REAIS publicados pelo veículo/autor:
    1) Usa o texto completo do próprio RSS quando já vier na íntegra (Substack, ConJur, JOTA, Enfoco, etc.)
    2) Caso contrário, baixa a página original, limpa chamadas/ruídos e extrai com trafilatura.
    3) Se houver paywall ou bloqueio, usa o trecho real disponível no RSS (nunca texto inventado).
    """
    parags_rss: list[str] = item.get("paragrafos_rss") or []
    chars_rss = sum(len(p) for p in parags_rss)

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
                    html_limpo = _pre_limpar_pagina_web(resp.text)
                    extraido = trafilatura.extract(
                        html_limpo,
                        include_comments=False,
                        include_tables=False,
                        no_fallback=False,
                    )
                    if extraido:
                        parags_web = [
                            _normalizar_espacos(p)
                            for p in extraido.split("\n")
                            if not _eh_paragrafo_ruido(_normalizar_espacos(p))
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
