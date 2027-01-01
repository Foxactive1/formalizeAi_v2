# Teste breve no Render (não é demo permanente)

O `render.yaml` na raiz sobe o FormalizeAI como web service Docker no
plano **free** do Render, só para um teste curto. Ele **não** é uma demo
permanente: dorme sozinho, perde os dados locais ao dormir e deve ser
suspenso ou apagado ao fim do teste.

## Por que breve, e o risco das horas

As 750 horas gratuitas mensais do Render são **compartilhadas entre
todos os serviços free da conta**. Um serviço acordado o mês inteiro
cabe raspando (~744h); um segundo acordado estoura a cota por volta do
dia 15 e o Render suspende **todos** os serviços free até o mês
seguinte. Por isso este Blueprint:

- usa `plan: free` (dorme após ~15 minutos sem tráfego; acordar leva
  cerca de 1 minuto);
- **não** tem keep-alive/ping automático — de propósito;
- usa `autoDeployTrigger: off` — push na `main` não acorda o serviço;
  deploy novo é manual, pelo painel.

Ao terminar o teste, **suspenda ou apague** o serviço no painel
(Settings → Suspend Service / Delete Service). Dormindo ele já não
consome horas, mas apagar é a garantia de que ninguém acorda o serviço
sem querer e de que a chave gerada deixa de existir.

## Como subir

1. No Render: **New → Blueprint**, conecte este repositório. O Render lê
   o `render.yaml` e mostra o serviço `formalizeai-teste`.
2. Preencha `GROQ_API_KEY` no painel quando ele pedir (`sync: false`:
   o valor fica só no Render, nunca no repositório nem em chat).
   `X_API_KEY` o próprio Render gera (`generateValue: true`).
3. Crie o Blueprint e aguarde o build/deploy. O health check é
   `/api/health`; sem `GROQ_API_KEY` ele responde 503 de propósito.
4. Abra a URL `*.onrender.com` do serviço, copie o valor de
   `X_API_KEY` da aba **Environment** do painel e cole no campo de
   chave da página (fica só na sessão do navegador). Sem a chave
   correta, as rotas de projeto/chat/geração/PDF respondem 401; sem
   chave definida no servidor, respondem 503 — nunca ficam abertas.
5. Teste o fluxo: criar projeto → entrevista guiada → gerar → painel
   de veredito → baixar `.md` e PDF.
6. **Encerre**: baixe o que quiser guardar e suspenda/apague o serviço.

## Limites honestos no plano free

- **Disco efêmero.** Sem Supabase configurado, projetos e SDDs ficam em
  arquivos locais (`/tmp`) e **somem a cada restart, spin-down ou
  redeploy**. Baixe o `.md`/PDF antes de encerrar. Para persistir,
  adicione `SUPABASE_URL`/`SUPABASE_KEY` manualmente no painel (com as
  tabelas do projeto criadas no Supabase) — fora do escopo deste teste.
- **Memória (512 MB) e CPU (0.1).** O Dockerfile roda 1 worker do
  gunicorn com 4 threads: 2 workers disputariam RAM com o WeasyPrint.
  Geração e PDF são lentos; um PDF grande pode estourar a memória e o
  Render reiniciar o serviço — se acontecer, baixe o `.md` e gere o
  PDF localmente via Docker.
- **PDF sem diagramas desenhados.** O Playwright não está nas
  dependências; no Render o PDF sai pelo WeasyPrint (libs de sistema já
  no Dockerfile), que não executa JavaScript: os blocos Mermaid vão
  como código, não como desenho. O documento na tela e o `.md` estão
  completos.
- **Geração longa.** O pipeline faz até 3 ciclos de geração/correção
  mais a revisão crítica; pode levar minutos. O gunicorn está com
  timeout de 300s (o padrão de 30s mataria o worker no meio) e a tela
  espera até 180s por requisição. Se a tela desistir antes, o servidor
  pode concluir e salvar mesmo assim: reabra o projeto pela lista e
  veja se o SDD apareceu antes de gerar de novo.
- **Cold start.** Primeira requisição após dormir leva cerca de
  1 minuto. Isso é do plano free, não um defeito da aplicação.
- **Sem Redis.** Cache e rate limit em memória do processo; somem no
  restart, o que para um teste breve é aceitável.
- **Chave do histórico.** Antes de qualquer vitrine pública, rotacione
  a chave Groq e a `X_API_KEY` que já apareceram em versões antigas do
  histórico do repositório (passo do dono; nenhum valor aqui). Para o
  teste, prefira uma chave Groq nova, só para ele, e revogue depois.
