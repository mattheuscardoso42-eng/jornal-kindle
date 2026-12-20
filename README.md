# Matinal de Niterói — Jornal Diário com IA para Kindle

Gerador automático de jornal matinal em **EPUB** (com capa E-Ink, sumário navegável e **Agenda Esportiva do Dia + Onde Assistir**), curado diariamente com Gemini + feeds RSS e com loop de melhoria contínua via feedback.

## Seções da Edição
1. **Capa & Editorial do Dia**
2. **Agenda Esportiva do Dia** (horário de Brasília + **onde assistir**)
3. **Vasco da Gama**
4. **Tênis**
5. **Esportes**
6. **Política** (Piauí, ICL Notícias, O Globo)
7. **Niterói** (notícias locais)
8. **Tecnologia**
9. **Crônicas & Substack**

## Como rodar pela primeira vez no PC

1. Instale as dependências:
   ```powershell
   pip install -r requirements.txt
   ```
2. Copie `.env.example` para `.env` e adicione sua `GEMINI_API_KEY` (pegue gratuitamente em https://aistudio.google.com/apikey).
3. Gere a primeira edição localmente (e copie direto pro Kindle se estiver no USB):
   ```powershell
   python gerar_jornal.py --sem-envio --copiar-usb
   ```
   O arquivo `.epub` será salvo na pasta `edicoes/`.

## Como enviar automaticamente todo dia para o Kindle (`@kindle.com`)

1. Na Amazon (*Gerenciar seu conteúdo e dispositivos → Preferências → Configurações de documentos pessoais*):
   - Anote o e-mail `@kindle.com` do seu Kindle.
   - Adicione seu e-mail remetente (ex: seu Gmail) na lista de **E-mails aprovados**.
2. Se usar Gmail, gere uma **Senha de App** em https://myaccount.google.com/apppasswords.
3. Preencha `KINDLE_EMAIL`, `SMTP_USER` e `SMTP_PASSWORD` no `.env` e teste:
   ```powershell
   python gerar_jornal.py
   ```
4. **Para rodar todo dia às 6h na nuvem (grátis, mesmo com PC desligado):**
   - Suba esta pasta para um repositório privado no GitHub.
   - Em *Settings → Secrets and variables → Actions*, cadastre `GEMINI_API_KEY`, `KINDLE_EMAIL`, `SMTP_USER` e `SMTP_PASSWORD`.
   - O workflow `.github/workflows/jornal_diario.yml` já está pronto!

## Como avaliar e melhorar o jornal todo dia

Depois de ler a edição no Kindle, rode:
```powershell
python avaliar.py
```
Ou direto em uma linha:
```powershell
python avaliar.py --nota 5 --comentario "Adorei a crônica da Piauí, mas quero mais detalhes de Niterói e jogos da WTA na agenda"
```
Você também pode adicionar qualquer Substack facilmente:
```powershell
python avaliar.py --adicionar-substack https://exemplo.substack.com
```
O script registra seu histórico em `historico/feedbacks.jsonl` e atualiza `config/perfil_editorial.md` automaticamente para a edição do dia seguinte.
