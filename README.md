# Portal PCP

Aba 1: projeção de chegadas e pacotes por hora (SOC que RECEBE).

## Estrutura
- `app.py` portal Streamlit
- `common.py` regras (cutoff, transit time, SPR, projeção)
- `job_semanal.py` recalcula SPR/TT e grava em `db_index_monitoring`
- `.github/workflows/job_semanal.yml` agenda o job (segunda 06:00 BRT)

## Passo a passo
1. Compartilhe como **Leitor** o monitoring e como **Editor** a planilha de parâmetros
   com `robo-dw@sanguine-willow-514517-g3.iam.gserviceaccount.com`.
2. Crie um repositório **privado** no GitHub e suba estes arquivos.
3. GitHub > Settings > Secrets and variables > Actions > crie `GCP_SA_JSON`
   com o conteúdo inteiro do JSON da chave.
4. Aba Actions > "Atualizar SPR e Transit Time" > Run workflow (1ª carga dos parâmetros).
5. share.streamlit.io > New app > aponte para `app.py` > Advanced settings > Secrets:
   cole o conteúdo de `.streamlit/secrets.toml.example` preenchido.
