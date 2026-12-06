# Babado da Fama — Reels automáticos

Automação da Página **Babado da Fama** no Facebook: a cada 30 minutos o
GitHub Actions busca 2 fofocas frescas, monta 2 Reels narrados
(1080x1920, ~30s) e publica na Página pela **API oficial do Meta** —
sem cartão de aprovação e sem ninguém precisar estar acordado.

> ⚠️ **Só na Página.** Nunca posta no perfil pessoal de Andre Luiz e
> nunca compartilha em grupos. Stories não entram aqui: a API oficial
> não publica stories de Página — os stories continuam manuais (ou pela
> rotina do Muse).

## Como funciona

1. **Busca** (`scripts/fetch_news.py`): lê os RSS de Portal Léo Dias,
   G1 e R7 (com fallback para o RSS do Google Notícias por site) e
   escolhe 2 assuntos frescos (últimas 24h), diferentes entre si e
   que ainda não estão no `posted.json`.
2. **Fotos** (`scripts/fetch_photos.py`): busca no Wikimedia Commons
   (reserva: Openverse) as 3 fotos livres **mais recentes** da pessoa
   citada (de preferência 2024-2026). Sem foto livre, o assunto é
   descartado — nunca copia foto de site de fofoca nem usa imagem de IA.
3. **Narração** (`scripts/narrate.py`): gera o áudio em pt-BR com
   Kokoro ONNX local (voz `pf_dora`, a mesma da rotina manual) —
   o modelo (~120 MB) é baixado uma vez e guardado em cache no
   workflow (`actions/cache`). Se o Kokoro falhar, cai para o
   [edge-tts](https://github.com/rany2/edge-tts) (voz
   `pt-BR-FranciscaNeural`, gratuita, sem chave de API).
4. **Montagem** (`scripts/build_reel.py`): porte do `build.sh` da
   rotina manual — 6 segmentos de 5s alternando as 3 fotos (zoom
   in/out), manchetes grandes em 3 blocos de 10s (tamanho da fonte
   calculado por medição real para caber na tela), selo
   `BABADO DA FAMA` no topo e `Fonte: ...` no rodapé, áudio
   normalizado (loudnorm). Saída: MP4 1080x1920, 30s, H.264 + AAC.
5. **Publicação** (`scripts/publish.py`): upload em 3 fases no
   endpoint oficial `/{page-id}/video_reels` (start → upload →
   finish com `video_state=PUBLISHED`) + legenda estilo Léo Dias,
   pergunta no final e muitas hashtags.
6. **Registro**: o que foi publicado entra no `posted.json`, que o
   workflow commita de volta ao repo — a próxima execução não repete.

## Colocar para rodar (só 3 passos manuais)

### 1. Criar o repositório
- No GitHub, crie um repositório **público** chamado
  `babado-da-fama-auto-poster` (repositório público = GitHub Actions
  grátis e ilimitado).
- Suba todos os arquivos desta pasta (botão **Add file → Upload
  files**, ou `git push`).

### 2. Criar o app no Meta e gerar o token da Página
1. Acesse [Meta for Developers](https://developers.facebook.com/apps)
   e crie um app (tipo **Empresa/Business**).
2. No painel do app, adicione o produto **Facebook Login** (ou
   **Pages API**) e anote o **App ID** e o **App Secret**.
3. **Caminho recomendado — System User (o token não expira):**
   no [Meta Business Suite](https://business.facebook.com/settings)
   → **Usuários → Usuários de sistema** → **Adicionar** (função
   **Admin**) → selecione a Página **Babado da Fama** e dê acesso
   **Gerenciar conteúdo da Página** → **Gerar token** com a
   permissão `pages_manage_posts`. Guarde o token.
   - *Alternativa:* token de longa duração via
     [Graph API Explorer](https://developers.facebook.com/tools/explorer/)
     (`pages_manage_posts`, trocar por token de 60 dias). Nesse caso
     o token precisa ser renovado a cada 60 dias.
4. Para uso na própria Página não é preciso App Review: em modo de
   desenvolvimento as permissões já funcionam para quem administra
   a Página. (O Review só seria exigido para postar em Páginas de
   terceiros.)

### 3. Guardar os segredos no repositório
Repo → **Settings → Secrets and variables → Actions → New
repository secret**:
- `FB_PAGE_ID` = `1107867659081196`
- `FB_PAGE_ACCESS_TOKEN` = o token do passo 2

Pronto: o workflow `Reels automáticos` já está agendado a cada
30 minutos (`*/30 * * * *`). Para testar na hora, vá em
**Actions → Babado da Fama — Reels automáticos → Run workflow**.
Sem os segredos, o workflow roda em **dry-run**: monta os Reels e
não publica (útil para validar).

## Testar no computador

```bash
pip install -r requirements.txt
sudo apt-get install -y ffmpeg fonts-dejavu-core
python3 scripts/run.py --dry-run --topics 1   # monta 1 Reels em work/
```

## Limitações conhecidas

- **Stories não automatizam** pela API oficial de Páginas.
- **Sem grupos e sem perfil pessoal**: por desenho, só a Página.
- O agendador do GitHub pode atrasar alguns minutos; o cron de
  30 min é aproximado.
- Renderizar 2 Reels leva ~10 min no runner (o zoompan é pesado);
  o `timeout-minutes` do workflow é 25 min, com folga.
- Os endereços dos RSS mudam com o tempo: se uma fonte parar de
  responder, o log da Action mostra `feed falhou ...` e o fallback
  do Google Notícias assume. Para trocar um feed, edite a lista
  `FEEDS` em `scripts/fetch_news.py`.
- Se o token for invalidado (troca de senha ou 2FA da conta do
  Facebook), as publicações falham com erro `190`: gere um token
  novo e atualize o segredo.
- A API de Reels exige vídeo vertical 9:16 H.264 — é exatamente o
  que `build_reel.py` gera.
