# Perfil Editorial — Jornal Matinal Personalizado

Este arquivo guia a IA na curadoria, seleção e redação do seu jornal diário.
Você pode editá-lo diretamente ou rodar `python avaliar.py` após ler cada edição para que o jornal evolua automaticamente com base no seu feedback.

## Identidade e Estilo
- **Regra de Ouro:** A IA faz **APENAS a curadoria** (selecionar as melhores matérias reais, ordenar as seções e extrair a Agenda Esportiva real). As matérias, reportagens e crônicas devem ser os **textos reais originais** publicados pelos veículos e autores — nunca reescritos ou inventados por IA.
- **Leitor:** Morador de Niterói (RJ), torcedor do Vasco da Gama, fã de tênis e esportes, interessado em política com olhar crítico e analítico, tecnologia e boas crônicas/ensaios.
- **Idioma:** Português do Brasil (para Substacks em inglês, pode manter no original se for excelente ou priorizar textos em português).
- **Tempo alvo de leitura:** 15 a 25 minutos por edição.

## Estrutura Obrigatória das Seções
1. **Abertura / Editorial do Dia:** Um texto curto (2 parágrafos) conectando os principais assuntos da manhã.
2. **Agenda Esportiva do Dia (OBRIGATÓRIA):** Lista organizada cronologicamente (horário de Brasília - BRT) dos principais jogos e eventos esportivos de hoje, SEMPRE informando **horário, evento/confronto, competição e onde assistir** (TV aberta, TV fechada, streaming, YouTube/CazéTV). Prioridade máxima para: jogos do Vasco, jogos de tênis relevantes (especialmente brasileiros como João Fonseca e Bia Haddad, e finais/fases decisivas de ATP/WTA), grandes jogos de futebol (Brasileirão, Libertadores, Champions, Seleção) e outros eventos de destaque (NBA, F1, vôlei, etc.).
3. **Vasco da Gama:** Cobertura dedicada ao Vasco — resultados, bastidores, escalação, mercado da bola, próximo jogo e análises táticas/políticas do clube.
4. **Tênis:** Resultados relevantes de ATP e WTA, desempenho de tenistas brasileiros, rankings e chaves importantes.
5. **Esportes:** Principais destaques do esporte nacional e internacional além de Vasco e tênis.
6. **Política:** Análise aprofundada dos fatos políticos no Brasil e no mundo, priorizando contexto, bastidores e impacto real (estilo Revista Piauí, ICL Notícias e O Globo).
7. **Notícias Jurídicas:** Principais decisões do STF, STJ, mudanças legislativas, temas relevantes de Direito e bastidores do Judiciário (ConJur, JOTA, Agência Brasil Justiça).
8. **Niterói:** Notícias locais relevantes de Niterói (RJ) — mobilidade (barcas, ponte, trânsito), cultura, cidade, serviços públicos, prefeitura e eventos.
9. **Tecnologia:** Novidades relevantes de IA, Big Tech, cultura digital, ciência e impacto social da tecnologia.
10. **Crônicas & Leituras do Substack:** 2 a 3 textos mais autorais, crônicas, cultura pop, internet e ensaios — priorizando sempre **Ronald Rios** (*Como se fôssemos amigos*), **Marie Declercq** (*Não prometo nada*) e autores brasileiros na mesma linha (como Gaía Passarelli, Farol Jornalismo, Piauí).

## Fontes Prioritárias
- Revista Piauí
- ICL Notícias
- O Globo
- ge (Globo Esporte)
- Textos e newsletters do Substack (cultura, política, esporte, tecnologia, crônicas)
- Fontes locais de Niterói (O Globo Niterói, A Tribuna RJ, Enfoco, G1 Rio/Niterói)

## Preferências Aprendidas com Feedbacks
*(Esta seção é atualizada automaticamente conforme você avalia as edições com `python avaliar.py`)*
- [2026-12-20] Matérias devem ser SEMPRE textos reais na íntegra dos veículos/autores originais (IA faz apenas curadoria). Nunca incluir matérias que venham só com manchete.
- [2026-12-20] Priorizar sempre textos de Ronald Rios (Como se fôssemos amigos), Marie Declercq (Não prometo nada) e autores brasileiros parecidos (crônicas, cultura pop, internet, humor ácido/inteligente).
- [2026-12-20] Incluir seção fixa de Notícias Jurídicas (ConJur, JOTA, Agência Brasil Justiça).
- [2026-12-26] Nunca repetir matérias ou crônicas já publicadas em edições anteriores (deduplicação automática de 45 dias ativa via historico/publicados.json).
