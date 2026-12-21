from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from google import genai
from pydantic import BaseModel, Field

from src.coletor import enriquecer_artigos_selecionados

BRT = timezone(timedelta(hours=-3))

DIAS_SEMANA = [
    "Segunda-feira",
    "Terça-feira",
    "Quarta-feira",
    "Quinta-feira",
    "Sexta-feira",
    "Sábado",
    "Domingo",
]

MESES = [
    "",
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
]

MODELOS_FALLBACK = ["gemini-4-hydrogen", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]


class EventoEsportivo(BaseModel):
    horario: str = Field(description="Horário no fuso de Brasília, ex: '16h00' ou 'A confirmar'")
    esporte: str = Field(description="Modalidade, ex: 'Futebol', 'Tênis', 'NBA', 'F1'")
    competicao: str = Field(description="Torneio/campeonato, ex: 'Brasileirão', 'ATP 500'")
    evento: str = Field(description="Confronto ou evento principal")
    onde_assistir: str = Field(description="Canais de TV e streaming no Brasil, ex: 'SporTV, Premiere, CazéTV'")
    destaque: bool = Field(
        default=False,
        description="True se for jogo do Vasco, brasileiro no tênis ou grande decisão do dia",
    )


class Materia(BaseModel):
    titulo: str = Field(description="Título real original da matéria")
    fonte: str = Field(description="Veículo e/ou autor original")
    olho: str = Field(description="Subtítulo/olho curto ou nota de 1 linha da curadoria")
    paragrafos: list[str] = Field(description="Parágrafos reais originais da matéria")
    url: str = Field(default="", description="URL original da matéria")


class SecaoJornal(BaseModel):
    id: str
    titulo: str
    materias: list[Materia]


class EdicaoJornal(BaseModel):
    data_iso: str
    data_extenso: str
    manchete_capa: str
    subtitulo_capa: str
    editorial: list[str]
    agenda_esportiva: list[EventoEsportivo]
    secoes: list[SecaoJornal]


# --- Schema usado APENAS pela IA (curadoria pura: escolhe IDs reais, não escreve matérias!) ---

class SelecaoSecaoIA(BaseModel):
    id: str = Field(description="ID da seção: vasco, tenis, esportes, politica, juridico, niteroi, tecnologia, cronicas_substack")
    titulo: str = Field(description="Título da seção, ex: 'Vasco da Gama'")
    itens_ids: list[str] = Field(
        description="Lista ordenada dos IDs exatos (ex: ['vasco_0', 'vasco_2']) das melhores matérias reais coletadas"
    )


class CuradoriaIA(BaseModel):
    manchete_capa: str = Field(description="Manchete curta de capa resumindo o principal destaque real do dia")
    subtitulo_capa: str = Field(description="Linha fina de 1 frase para a capa")
    editorial: list[str] = Field(
        description="1 ou 2 parágrafos curtos de curadoria apresentando os destaques reais selecionados hoje"
    )
    agenda_esportiva: list[EventoEsportivo] = Field(
        description="Agenda esportiva de HOJE extraída dos textos/feeds reais de jogos de hoje e onde assistir"
    )
    secoes: list[SelecaoSecaoIA] = Field(
        description="Seleção de IDs reais na ordem: vasco, tenis, esportes, politica, juridico, niteroi, tecnologia, cronicas_substack"
    )


def data_hoje_brt() -> tuple[str, str]:
    agora = datetime.now(BRT)
    data_iso = agora.strftime("%Y-%m-%d")
    dia_sem = DIAS_SEMANA[agora.weekday()]
    mes = MESES[agora.month]
    data_extenso = f"{dia_sem}, {agora.day} de {mes} de {agora.year}"
    return data_iso, data_extenso


def _criar_interacao_com_fallback(
    client: genai.Client,
    modelo_preferido: str,
    **kwargs: Any,
) -> Any:
    ordem = [modelo_preferido] + [m for m in MODELOS_FALLBACK if m != modelo_preferido]
    ultimo_erro: Exception | None = None
    for modelo in ordem:
        try:
            return client.interactions.create(model=modelo, **kwargs)
        except Exception as exc:
            msg = str(exc)
            if any(cod in msg for cod in ("503", "429", "service_unavailable", "RESOURCE_EXHAUSTED", "high demand")):
                print(f"[aviso] Modelo {modelo} indisponível no momento; tentando fallback...", flush=True)
                ultimo_erro = exc
                continue
            raise
    raise RuntimeError(f"Todos os modelos falharam. Último erro: {ultimo_erro}")


def _formatar_catalogo_para_curadoria(dados_rss: dict[str, dict[str, Any]]) -> str:
    blocos: list[str] = []
    for sec_id, sec_info in dados_rss.items():
        linhas = [f"### {sec_info['nome']} ({sec_id})"]
        for item in sec_info["itens"][:16]:
            chars_disp = sum(len(p) for p in item.get("paragrafos_rss", []))
            tem_texto = "texto-completo-rss" if chars_disp >= 900 else "web/trecho"
            url_tipo = "direto" if "news.google.com" not in item.get("url", "") else "google-news"
            linhas.append(
                f"- ID={item['id']} | [{item['fonte']}] ({item['data']}, {tem_texto}, {url_tipo})\n"
                f"  Título: {item['titulo']}\n"
                f"  Trecho: {item['resumo']}"
            )
        blocos.append("\n".join(linhas))
    return "\n\n".join(blocos)


def _pesquisar_agenda_tempo_real(client: genai.Client, model: str, data_extenso: str, data_iso: str) -> str:
    prompt_busca = f"""Hoje é {data_extenso} ({data_iso}), horário de Brasília (BRT).
Liste os principais jogos e eventos esportivos que acontecem HOJE ({data_iso}) com horário (BRT), competição, confronto e onde assistir no Brasil (Globo, SporTV, Premiere, ESPN, Disney+, CazéTV, YouTube, etc.). Priorize Vasco, tênis (ATP/WTA/brasileiros), futebol e grandes eventos."""
    try:
        interaction = _criar_interacao_com_fallback(
            client,
            model,
            input=prompt_busca,
            tools=[{"type": "google_search"}],
        )
        return interaction.output_text or ""
    except Exception:
        return ""


def curar_edicao(
    dados_rss: dict[str, dict[str, Any]],
    caminho_perfil: Path,
    numero_edicao: int,
) -> EdicaoJornal:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY não encontrada! Copie .env.example para .env e adicione sua chave."
        )

    model = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen")
    client = genai.Client(api_key=api_key, http_options={"retry_options": {"attempts": 1}})

    data_iso, data_extenso = data_hoje_brt()
    perfil_editorial = caminho_perfil.read_text(encoding="utf-8")

    # Mapa global ID -> item real coletado
    mapa_itens: dict[str, dict[str, Any]] = {}
    for sec_info in dados_rss.values():
        for item in sec_info["itens"]:
            mapa_itens[item["id"]] = item

    # Tenta busca em tempo real apenas para a Agenda Esportiva (se disponível na cota)
    agenda_web = _pesquisar_agenda_tempo_real(client, model, data_extenso, data_iso)

    # Enriquecer 2-3 matérias reais de agenda esportiva caso a busca web nativa esteja indisponível
    texto_agenda_rss = ""
    itens_agenda = dados_rss.get("agenda_esportiva", {}).get("itens", [])[:4]
    if itens_agenda:
        textos_ag = enriquecer_artigos_selecionados(itens_agenda)
        blocos_ag = []
        for it in itens_agenda:
            parags = textos_ag.get(it["id"], [])
            blocos_ag.append(f"[{it['fonte']}] {it['titulo']}\n" + "\n".join(parags[:8]))
        texto_agenda_rss = "\n\n".join(blocos_ag)

    catalogo = _formatar_catalogo_para_curadoria(dados_rss)

    prompt_curadoria = f"""Você é o CURADOR editorial de um jornal matinal para Kindle.
Hoje é {data_extenso} ({data_iso}) — Edição nº {numero_edicao}.

IMPORTANTE: Você NÃO vai escrever as matérias! Os textos REAIS originais publicados pelos veículos serão inseridos automaticamente no EPUB a partir dos IDs que você selecionar.
Sua tarefa é APENAS:
1. Escolher os melhores IDs reais para cada seção (evitando matérias duplicadas ou clickbait).
2. Priorizar itens marcados como `texto-completo-rss` ou `direto` (pois permitem extrair o texto real integral da reportagem/crônica!).
3. Extrair a Agenda Esportiva de HOJE ({data_iso}) com horários (BRT) e onde assistir a partir das fontes de agenda abaixo (não invente jogos).

=== PERFIL EDITORIAL DO LEITOR ===
{perfil_editorial}

=== FONTES DA AGENDA ESPORTIVA DE HOJE ===
{agenda_web}
{texto_agenda_rss}

=== CATÁLOGO DE MATÉRIAS REAIS COLETADAS ===
{catalogo}

=== QUANTIDADE POR SEÇÃO ===
- `vasco` ("Vasco da Gama"): 2 a 3 IDs
- `tenis` ("Tênis"): 2 a 3 IDs
- `esportes` ("Esportes"): 2 a 3 IDs
- `politica` ("Política"): 3 a 4 IDs (priorize Revista Piauí, ICL Notícias, Nexo e O Globo)
- `juridico` ("Notícias Jurídicas"): 2 a 3 IDs (ConJur, JOTA, Agência Brasil Justiça)
- `niteroi` ("Niterói"): 2 a 3 IDs (notícias reais de Niterói)
- `tecnologia` ("Tecnologia"): 2 a 3 IDs
- `cronicas_substack` ("Crônicas & Substack"): 2 a 3 IDs (priorize sempre Ronald Rios, Marie Declercq e autores brasileiros parecidos como Gaía Passarelli e Farol Jornalismo)

Use APENAS IDs exatos que existem no catálogo acima."""

    print("-> IA selecionando as melhores matérias reais (curadoria pura)...", flush=True)
    interaction = _criar_interacao_com_fallback(
        client,
        model,
        input=prompt_curadoria,
        response_format=CuradoriaIA.model_json_schema(),
    )

    texto_json = interaction.output_text
    if not texto_json:
        raise RuntimeError("O modelo retornou resposta vazia na curadoria.")

    curadoria = CuradoriaIA.model_validate(json.loads(texto_json))

    # Coleta todos os itens selecionados válidos (sem duplicatas)
    ids_unicos: list[str] = []
    vistos: set[str] = set()
    for sec in curadoria.secoes:
        for item_id in sec.itens_ids:
            if item_id in mapa_itens and item_id not in vistos:
                vistos.add(item_id)
                ids_unicos.append(item_id)

    itens_escolhidos = [mapa_itens[iid] for iid in ids_unicos]
    print(f"-> Extraindo o texto real original de {len(itens_escolhidos)} matérias selecionadas...", flush=True)
    textos_reais = enriquecer_artigos_selecionados(itens_escolhidos)

    # Monta a edição final usando os textos 100% REAIS!
    secoes_finais: list[SecaoJornal] = []
    for sec in curadoria.secoes:
        materias_sec: list[Materia] = []
        for item_id in sec.itens_ids:
            item = mapa_itens.get(item_id)
            if not item:
                continue
            parags = textos_reais.get(item_id) or [item.get("resumo", "")]
            # Ignora matérias que vieram só com manchete / trecho minúsculo (< 250 chars)
            if sum(len(p) for p in parags) < 250:
                continue
            fonte_display = item["fonte"]
            if item.get("autor"):
                fonte_display = f"{item['fonte']} — por {item['autor']}"
            olho = f"Publicado em {item['data']}" if item.get("data") != "sem data" else ""
            materias_sec.append(
                Materia(
                    titulo=item["titulo"],
                    fonte=fonte_display,
                    olho=olho,
                    paragrafos=parags,
                    url=item.get("url", ""),
                )
            )
        if materias_sec:
            secoes_finais.append(
                SecaoJornal(id=sec.id, titulo=sec.titulo, materias=materias_sec)
            )

    return EdicaoJornal(
        data_iso=data_iso,
        data_extenso=data_extenso,
        manchete_capa=curadoria.manchete_capa,
        subtitulo_capa=curadoria.subtitulo_capa,
        editorial=curadoria.editorial,
        agenda_esportiva=curadoria.agenda_esportiva,
        secoes=secoes_finais,
    )
