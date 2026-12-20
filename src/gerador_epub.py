from __future__ import annotations

import html
import io
import textwrap
from pathlib import Path

from ebooklib import epub
from PIL import Image, ImageDraw, ImageFont

from src.curador import EdicaoJornal

CSS_JORNAL = """
body {
    font-family: Georgia, "Times New Roman", serif;
    line-height: 1.55;
    margin: 0.6em;
    color: #111111;
}
.masthead {
    text-align: center;
    border-top: 3px solid #000000;
    border-bottom: 1px solid #000000;
    padding: 0.6em 0 0.5em 0;
    margin-bottom: 0.3em;
}
.masthead h1 {
    font-size: 1.8em;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    margin: 0;
}
.meta-bar {
    text-align: center;
    font-size: 0.85em;
    border-bottom: 2px solid #000000;
    padding-bottom: 0.45em;
    margin-bottom: 1.1em;
    color: #333333;
}
h1.secao-titulo {
    font-size: 1.5em;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    border-bottom: 2px solid #000000;
    padding-bottom: 0.25em;
    margin-top: 0.2em;
    margin-bottom: 0.9em;
}
.manchete-capa {
    font-size: 1.45em;
    font-weight: bold;
    line-height: 1.25;
    margin: 0.5em 0 0.3em 0;
}
.subtitulo-capa {
    font-size: 1.02em;
    font-style: italic;
    color: #333333;
    margin-bottom: 1em;
}
.materia {
    margin-bottom: 1.6em;
    padding-bottom: 1.1em;
    border-bottom: 1px solid #cccccc;
}
.materia:last-child {
    border-bottom: none;
}
.fonte-tag {
    font-family: sans-serif;
    font-size: 0.75em;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #444444;
    margin-bottom: 0.2em;
}
h2.materia-titulo {
    font-size: 1.22em;
    line-height: 1.25;
    margin: 0.1em 0 0.35em 0;
}
p.olho {
    font-style: italic;
    font-size: 0.96em;
    color: #333333;
    margin: 0 0 0.7em 0;
}
p {
    text-align: justify;
    margin: 0 0 0.7em 0;
}
.evento-card {
    border-left: 3px solid #666666;
    padding: 0.45em 0.7em;
    margin-bottom: 0.75em;
    background-color: #f7f7f7;
}
.evento-destaque {
    border-left: 5px solid #000000;
    background-color: #efefef;
}
.evento-hora {
    font-family: sans-serif;
    font-weight: bold;
    font-size: 0.9em;
}
.evento-nome {
    font-weight: bold;
    font-size: 1.05em;
    margin: 0.15em 0;
}
.evento-onde {
    font-family: sans-serif;
    font-size: 0.88em;
    color: #222222;
}
.feedback-box {
    border: 2px solid #000000;
    padding: 0.9em;
    margin-top: 1em;
}
.feedback-box h2 {
    margin-top: 0;
    font-size: 1.15em;
    text-transform: uppercase;
}
.url-ref {
    font-family: sans-serif;
    font-size: 0.72em;
    color: #555555;
    word-break: break-all;
}
"""


def _carregar_fonte(tamanho: int, negrito: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidatos = (
        ["georgiaz.ttf", "georgiab.ttf", "timesbd.ttf", "DejaVuSerif-Bold.ttf", "arialbd.ttf"]
        if negrito
        else ["georgia.ttf", "times.ttf", "DejaVuSerif.ttf", "arial.ttf"]
    )
    pastas = [
        Path("C:/Windows/Fonts"),
        Path("/usr/share/fonts/truetype/dejavu"),
        Path("/usr/share/fonts/truetype/liberation"),
    ]
    for pasta in pastas:
        for nome in candidatos:
            arq = pasta / nome
            if arq.exists():
                try:
                    return ImageFont.truetype(str(arq), tamanho)
                except Exception:
                    pass
    return ImageFont.load_default()


def _gerar_capa_png(edicao: EdicaoJornal, nome_jornal: str, numero_edicao: int) -> bytes:
    """Cria uma capa de jornal em preto e branco otimizada para tela E-Ink."""
    w, h = 600, 800
    img = Image.new("L", (w, h), 255)
    draw = ImageDraw.Draw(img)

    # Moldura editorial
    draw.rectangle([24, 24, w - 24, h - 24], outline=0, width=3)
    draw.rectangle([32, 32, w - 32, h - 32], outline=0, width=1)

    f_titulo = _carregar_fonte(42, negrito=True)
    f_meta = _carregar_fonte(18, negrito=False)
    f_manchete = _carregar_fonte(30, negrito=True)
    f_sub = _carregar_fonte(20, negrito=False)
    f_secao = _carregar_fonte(18, negrito=True)

    # Cabeçalho do jornal
    y = 58
    titulo_up = nome_jornal.upper()
    bbox = draw.textbbox((0, 0), titulo_up, font=f_titulo)
    tw = bbox[2] - bbox[0]
    draw.text(((w - tw) / 2, y), titulo_up, fill=0, font=f_titulo)
    y += 62

    draw.line([50, y, w - 50, y], fill=0, width=3)
    y += 12

    meta = f"EDIÇÃO Nº {numero_edicao}  •  {edicao.data_extenso}"
    bbox = draw.textbbox((0, 0), meta, font=f_meta)
    mw = bbox[2] - bbox[0]
    draw.text(((w - mw) / 2, y), meta, fill=40, font=f_meta)
    y += 32

    draw.line([50, y, w - 50, y], fill=0, width=1)
    y += 42

    # Manchete principal
    for linha in textwrap.wrap(edicao.manchete_capa, width=26)[:5]:
        draw.text((54, y), linha, fill=0, font=f_manchete)
        y += 40

    y += 14
    for linha in textwrap.wrap(edicao.subtitulo_capa, width=42)[:4]:
        draw.text((54, y), linha, fill=60, font=f_sub)
        y += 28

    # Lista de seções na parte inferior
    y_rodape = 540
    draw.line([50, y_rodape, w - 50, y_rodape], fill=0, width=2)
    y_rodape += 18
    draw.text((54, y_rodape), "NESTA EDIÇÃO:", fill=0, font=f_secao)
    y_rodape += 30

    itens_indice = ["• Agenda Esportiva do Dia (+ Onde Assistir)"] + [
        f"• {s.titulo}" for s in edicao.secoes
    ]
    for item in itens_indice[:8]:
        draw.text((58, y_rodape), item, fill=30, font=f_meta)
        y_rodape += 24

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _esc(texto: str) -> str:
    return html.escape(texto or "")


def gerar_epub(
    edicao: EdicaoJornal,
    pasta_saida: Path,
    nome_jornal: str = "Matinal de Niterói",
    numero_edicao: int = 1,
) -> Path:
    pasta_saida.mkdir(parents=True, exist_ok=True)
    book = epub.EpubBook()

    identificador = f"jornal-kindle-{edicao.data_iso}-ed{numero_edicao}"
    book.set_identifier(identificador)
    book.set_title(f"{nome_jornal} — {edicao.data_iso}")
    book.set_language("pt")
    book.add_author(f"{nome_jornal} (Curadoria IA)")

    # Capa E-Ink
    capa_bytes = _gerar_capa_png(edicao, nome_jornal, numero_edicao)
    book.set_cover("cover.png", capa_bytes)

    # CSS
    nav_css = epub.EpubItem(
        uid="style_jornal",
        file_name="style/jornal.css",
        media_type="text/css",
        content=CSS_JORNAL.encode("utf-8"),
    )
    book.add_item(nav_css)

    capitulos: list[epub.EpubHtml] = []

    # 1. Capa / Editorial
    editorial_html = "".join(f"<p>{_esc(p)}</p>" for p in edicao.editorial)
    cap_capa = epub.EpubHtml(
        title="Capa & Editorial",
        file_name="00_editorial.xhtml",
        lang="pt",
    )
    cap_capa.content = f"""
    <html><head><link rel="stylesheet" href="style/jornal.css" type="text/css"/></head>
    <body>
      <div class="masthead"><h1>{_esc(nome_jornal)}</h1></div>
      <div class="meta-bar">Edição nº {numero_edicao} &bull; {_esc(edicao.data_extenso)}</div>
      <div class="manchete-capa">{_esc(edicao.manchete_capa)}</div>
      <div class="subtitulo-capa">{_esc(edicao.subtitulo_capa)}</div>
      {editorial_html}
    </body></html>
    """
    cap_capa.add_item(nav_css)
    book.add_item(cap_capa)
    capitulos.append(cap_capa)

    # 2. Agenda Esportiva do Dia
    blocos_agenda: list[str] = []
    if not edicao.agenda_esportiva:
        blocos_agenda.append("<p>Sem eventos esportivos cadastrados para hoje.</p>")
    else:
        for ev in edicao.agenda_esportiva:
            classe = "evento-card evento-destaque" if ev.destaque else "evento-card"
            estrela = "&#9733; " if ev.destaque else ""
            blocos_agenda.append(
                f"""
                <div class="{classe}">
                  <div class="evento-hora">{estrela}{_esc(ev.horario)} (BRT) &bull; {_esc(ev.esporte)} &mdash; {_esc(ev.competicao)}</div>
                  <div class="evento-nome">{_esc(ev.evento)}</div>
                  <div class="evento-onde"><strong>Onde assistir:</strong> {_esc(ev.onde_assistir)}</div>
                </div>
                """
            )

    cap_agenda = epub.EpubHtml(
        title="Agenda Esportiva (+ Onde Assistir)",
        file_name="01_agenda_esportiva.xhtml",
        lang="pt",
    )
    cap_agenda.content = f"""
    <html><head><link rel="stylesheet" href="style/jornal.css" type="text/css"/></head>
    <body>
      <h1 class="secao-titulo">Agenda Esportiva do Dia</h1>
      <p><em>Horários no fuso de Brasília (BRT) &mdash; {_esc(edicao.data_extenso)}. Eventos com &#9733; são destaques do seu perfil.</em></p>
      {"".join(blocos_agenda)}
    </body></html>
    """
    cap_agenda.add_item(nav_css)
    book.add_item(cap_agenda)
    capitulos.append(cap_agenda)

    # 3. Seções de Notícias & Crônicas
    for idx, secao in enumerate(edicao.secoes, start=2):
        materias_html: list[str] = []
        for mat in secao.materias:
            parags = "".join(f"<p>{_esc(p)}</p>" for p in mat.paragrafos)
            url_html = (
                f'<div class="url-ref">Fonte: {_esc(mat.url)}</div>'
                if mat.url
                else ""
            )
            materias_html.append(
                f"""
                <div class="materia">
                  <div class="fonte-tag">{_esc(mat.fonte)}</div>
                  <h2 class="materia-titulo">{_esc(mat.titulo)}</h2>
                  <p class="olho">{_esc(mat.olho)}</p>
                  {parags}
                  {url_html}
                </div>
                """
            )

        cap_sec = epub.EpubHtml(
            title=secao.titulo,
            file_name=f"{idx:02d}_{secao.id}.xhtml",
            lang="pt",
        )
        cap_sec.content = f"""
        <html><head><link rel="stylesheet" href="style/jornal.css" type="text/css"/></head>
        <body>
          <h1 class="secao-titulo">{_esc(secao.titulo)}</h1>
          {"".join(materias_html)}
        </body></html>
        """
        cap_sec.add_item(nav_css)
        book.add_item(cap_sec)
        capitulos.append(cap_sec)

    # 4. Cartão de Avaliação da Edição (loop de melhoria contínua)
    cap_feedback = epub.EpubHtml(
        title="Avaliar esta Edição",
        file_name="99_avaliacao.xhtml",
        lang="pt",
    )
    cap_feedback.content = f"""
    <html><head><link rel="stylesheet" href="style/jornal.css" type="text/css"/></head>
    <body>
      <div class="feedback-box">
        <h2>Avalie a Edição nº {numero_edicao} ({_esc(edicao.data_iso)})</h2>
        <p>Este jornal melhora todo dia com o seu retorno. Depois de ler, rode no PC:</p>
        <p><strong>python avaliar.py</strong> (ou me conte direto no chat o que achou!)</p>
        <p><strong>Perguntas rápidas para pensar:</strong></p>
        <ul>
          <li>A <strong>Agenda Esportiva</strong> trouxe todos os jogos e canais certos?</li>
          <li>A cobertura de <strong>Vasco</strong> e <strong>Tênis</strong> teve o nível de detalhe ideal?</li>
          <li>O tamanho da edição ficou bom (curto, ideal ou longo demais)?</li>
          <li>Alguma seção (<strong>Política, Niterói, Tecnologia, Crônicas/Substack</strong>) merece mais ou menos espaço?</li>
          <li>Quer adicionar algum <strong>Substack</strong> ou fonte nova?</li>
        </ul>
      </div>
    </body></html>
    """
    cap_feedback.add_item(nav_css)
    book.add_item(cap_feedback)
    capitulos.append(cap_feedback)

    book.toc = tuple(capitulos)
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = ["nav", *capitulos]

    arquivo_saida = pasta_saida / f"jornal_{edicao.data_iso}_ed{numero_edicao}.epub"
    epub.write_epub(str(arquivo_saida), book, {})
    return arquivo_saida
