# Como subir este repositório no GitHub

> Por que este guia existe: o conector do GitHub do Muse não consegue
> **criar** repositórios (o token de integração retorna 403). Criar o
> repo leva 1 minuto no site; depois é só subir estes arquivos.

## Passo 1 — Criar o repositório (1 minuto, no celular ou no computador)

1. Abra https://github.com/new (login: **al26111600-cmd**).
2. **Repository name:** `babado-da-fama-auto-poster`
3. **Description:** `Automação da página Babado da Fama: 2 Reels narrados a cada 30 minutos pela API oficial do Meta.`
4. Marque **Public**.
5. Marque **Add a README file** (pode ser qualquer texto — será substituído).
6. Clique em **Create repository**.

## Passo 2 — Subir os arquivos

**Opção A — pelo site (mais fácil, e é o ÚNICO jeito para o
workflow):**
1. Dentro do repositório, clique em **Add file → Upload files**.
2. Selecione TODOS os arquivos e pastas desta pasta `repo/`
   (`README.md`, `posted.json`, `requirements.txt`, `.gitignore`,
   `.github/`, `scripts/`).
3. Clique em **Commit changes**.

> ⚠️ O arquivo `.github/workflows/reels.yml` SÓ sobe pelo site
> (ou por git no terminal). O app do Muse não tem permissão de
> workflows no GitHub, então esse arquivo dá erro 403 se tentado
> pelo conector — não é bug, é limitação do app. Os demais arquivos
> o Muse até consegue enviar pelo conector, mas pedindo um cartão
> de aprovação por arquivo.

**Opção B — pelo terminal:**
```bash
git clone https://github.com/al26111600-cmd/babado-da-fama-auto-poster.git
cp -r repo/* babado-da-fama-auto-poster/
cd babado-da-fama-auto-poster
git add -A && git commit -m "Automação Babado da Fama" && git push
```

## Passo 3 — Segredos (obrigatório para publicar)

Repo → **Settings → Secrets and variables → Actions → New repository secret**:
- `FB_PAGE_ID` = `1107867659081196`
- `FB_PAGE_ACCESS_TOKEN` = token da Página (ver o passo a passo no
  `README.md`, seção "Colocar para rodar").

## Passo 4 — Testar

**Actions → Babado da Fama — Reels automáticos → Run workflow.**
Sem os segredos, ele roda em dry-run (monta os Reels sem publicar).
Com os segredos, o primeiro Reels já sai na Página.

> Depois que o repo existir, o Muse consegue enviar atualizações de
> arquivos para ele pelo conector (desde que o GitHub App esteja
> instalado no repositório — em Settings → GitHub Apps, ou escolhendo
> "All repositories" na instalação).
