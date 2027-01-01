# Security hardening — FormalizeAI

## Alterações desta branch

- Rotas protegidas falham de forma fechada (HTTP 503) quando `X_API_KEY` não está configurada; chaves inválidas recebem HTTP 401.
- Comparação de API Key em tempo constante.
- Validação de identificadores de projeto antes de acessar banco ou armazenamento local.
- Sanitização allowlist do HTML convertido para PDF; scripts, imagens e atributos de evento não são permitidos.
- Mermaid usa `securityLevel: strict`.
- Rate limiting Redis executa limpeza, contagem e inclusão em um script Lua atômico; identificadores são derivados por SHA-256 e membros não colidem.
- CORS cross-origin só é habilitado para origens explicitamente definidas em `CORS_ORIGINS`.
- Pipeline GitHub Actions executa compilação e testes.

## Configuração necessária

Configure em cada ambiente:

- `X_API_KEY`: segredo aleatório forte, diferente de `SECRET_KEY`.
- `SECRET_KEY`: segredo independente para assinatura JWT.
- `CORS_ORIGINS`: lista separada por vírgula com as origens exatas do frontend, incluindo protocolo e porta quando aplicável.

Não use chaves de exemplo em produção. Armazene segredos no gerenciador de variáveis do provedor de hospedagem.

## Compatibilidade e implantação

As rotas existentes e seus payloads não foram redesenhados. A mudança intencional é que rotas protegidas deixam de ficar públicas quando `X_API_KEY` está vazia. Antes do deploy, confirme que todos os consumidores enviam o header `X-Api-Key` e configure `CORS_ORIGINS` com a origem real do frontend.

A sanitização remove imagens e elementos ativos do HTML do PDF. Diagramas Mermaid devem ser verificados no ambiente de staging.

## Verificações

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m compileall -q .
pytest -q
```

## Pendências operacionais

- Rotacionar credenciais que possam ter aparecido em commits antigos; sanitizar histórico Git não substitui rotação.
- Validar a configuração CORS com os domínios reais.
- Testar PDF, Supabase e Redis em staging.
- Adicionar autenticação de usuário e autorização por organização antes de oferecer multi-tenant.
- Configurar CSP/HSTS no proxy ou plataforma de hospedagem.
