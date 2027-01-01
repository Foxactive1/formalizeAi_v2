"""Contrato do teste breve no Render (render.yaml + Dockerfile).

Testes de texto, sem importar a aplicação: o Blueprint precisa manter
o serviço free, dormindo e sem segredo no repositório, e o Dockerfile
precisa escutar na porta que o Render injeta, com fôlego para a
geração longa caber em 512 MB.
"""

from pathlib import Path

ROOT = Path(__file__).parent
RENDER_YAML = (ROOT / "render.yaml").read_text(encoding="utf-8")
DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")


def test_blueprint_servico_free_dormindo_sem_keepalive():
    assert "type: web" in RENDER_YAML
    assert "runtime: docker" in RENDER_YAML
    assert "plan: free" in RENDER_YAML
    # Push na main não acorda o serviço: deploy é manual.
    assert "autoDeployTrigger: off" in RENDER_YAML
    # Health na rota real do blueprint /api.
    assert "healthCheckPath: /api/health" in RENDER_YAML


def test_blueprint_sem_valor_de_segredo():
    # Groq preenchida no painel; trava gerada pelo Render.
    assert "key: GROQ_API_KEY" in RENDER_YAML
    assert "sync: false" in RENDER_YAML
    assert "key: X_API_KEY" in RENDER_YAML
    assert "generateValue: true" in RENDER_YAML
    # Nenhum valor literal de chave no Blueprint.
    for linha in RENDER_YAML.splitlines():
        if "API_KEY" in linha and "value:" in linha:
            raise AssertionError(f"valor literal de chave: {linha}")


def test_dockerfile_porta_do_ambiente_e_timeout_de_geracao():
    # Render injeta PORT; fixar 5000 deixaria o serviço inalcançável.
    assert "${PORT:-5000}" in DOCKERFILE
    assert "app:create_app()" in DOCKERFILE
    # Geração longa (ciclos + revisão) não cabe no timeout padrão de 30s.
    assert "--timeout 300" in DOCKERFILE
    # 512 MB no free: um worker só, threads para health durante a geração.
    assert "--workers 1" in DOCKERFILE
    assert "--threads 4" in DOCKERFILE
