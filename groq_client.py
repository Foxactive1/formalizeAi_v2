import json
import logging
import time
from hashlib import sha256
from functools import wraps
from groq import Groq
from config import (
    GROQ_API_KEY, MAX_HISTORY_LENGTH, DEFAULT_MODEL, AVAILABLE_MODELS,
    GENERATION_TEMPERATURE, GENERATION_MAX_TOKENS, ALLOW_WEAK_FALLBACK,
)
from cache import get_cache, set_cache

log = logging.getLogger("formalizeai")

# Lista de fallback em caso de falha do modelo preferido
MODEL_FALLBACK_PRIORITY = [
    "llama-3.3-70b-versatile",
    "mixtral-8x7b-32768",
    "llama-3.1-8b-instant",
    "gemma2-9b-it",
]

# Modelos fracos para gerar um SDD de 15 seções com diagramas: só entram
# no fallback se SDD_ALLOW_WEAK_FALLBACK=true. Sem isso, preferimos erro
# declarado a documento ruim aprovado em silêncio. Um modelo fraco
# escolhido explicitamente pelo usuário continua sendo tentado (e o
# resultado declara qual modelo gerou).
WEAK_MODELS = {"llama-3.1-8b-instant", "gemma2-9b-it"}

# Teto conservador de tokens de saída por modelo, respeitando o limite
# do provedor e a janela de contexto total (ex.: gemma2-9b-it tem
# contexto de 8.192 tokens no total; o llama-3.3-70b-versatile aceita
# até 32.768 tokens de saída na Groq).
MODEL_MAX_OUTPUT_TOKENS = {
    "llama-3.3-70b-versatile": 32768,
    "mixtral-8x7b-32768": 8192,
    "llama-3.1-8b-instant": 8192,
    "gemma2-9b-it": 4096,
}


def _effective_max_tokens(model: str, requested: int) -> int:
    cap = MODEL_MAX_OUTPUT_TOKENS.get(model)
    return min(requested, cap) if cap else requested


def _get_client():
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY não configurada")
    return Groq(api_key=GROQ_API_KEY)

def _trim_history(messages: list) -> list:
    system_msgs = [m for m in messages if m.get("role") == "system"]
    other_msgs = [m for m in messages if m.get("role") != "system"]
    if len(other_msgs) <= MAX_HISTORY_LENGTH:
        return system_msgs + other_msgs
    return system_msgs + other_msgs[-MAX_HISTORY_LENGTH:]

def _cache_key(messages: list, model: str, temperature: float,
               max_tokens: int) -> str:
    # Temperatura e teto de tokens entram na chave: mudar a configuração
    # de geração não pode servir resposta gerada com os limites antigos.
    payload = json.dumps(
        {"messages": messages[-10:], "model": model,
         "temperature": temperature, "max_tokens": max_tokens},
        sort_keys=True)
    return sha256(payload.encode()).hexdigest()

def retry_with_backoff(retries=3, backoff=2):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for i in range(retries):
                try:
                    return func(*args, **kwargs)
                except RuntimeError as e:
                    if "429" in str(e) and i < retries - 1:
                        wait = backoff ** i
                        log.warning(f"Groq 429, retrying in {wait}s...")
                        time.sleep(wait)
                    else:
                        raise
            return None
        return wrapper
    return decorator

@retry_with_backoff(retries=3, backoff=2)
def generate_response_detailed(messages: list, model: str = None,
                               temperature: float = None,
                               max_tokens: int = None) -> dict:
    """Geração direta com metadados: modelo, finish_reason e truncamento.

    Retorna {content, model, finish_reason, truncated, temperature,
    max_tokens}. Truncamento é finish_reason == "length": a resposta
    cortada pelo limite de tokens nunca passa como completa.
    """
    if model is None:
        model = DEFAULT_MODEL
    if temperature is None:
        temperature = GENERATION_TEMPERATURE
    if max_tokens is None:
        max_tokens = GENERATION_MAX_TOKENS
    max_tokens = _effective_max_tokens(model, max_tokens)
    trimmed = _trim_history(messages)
    key = _cache_key(trimmed, model, temperature, max_tokens)
    cached = get_cache(key)
    if cached:
        log.info("Cache hit")
        if isinstance(cached, dict) and "content" in cached:
            return dict(cached)
        if isinstance(cached, str):
            try:
                parsed = json.loads(cached)
            except (ValueError, TypeError):
                parsed = None
            if isinstance(parsed, dict) and "content" in parsed:
                return parsed
            # Cache antigo, só com o texto da resposta.
            return {"content": cached, "model": model,
                    "finish_reason": None, "truncated": False,
                    "temperature": temperature, "max_tokens": max_tokens}
        return {"content": cached.get("response", ""), "model": model,
                "finish_reason": None, "truncated": False,
                "temperature": temperature, "max_tokens": max_tokens}

    try:
        client = _get_client()
        completion = client.chat.completions.create(
            model=model,
            messages=trimmed,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        choice = completion.choices[0]
        response = choice.message.content
        finish_reason = getattr(choice, "finish_reason", None)
        result = {
            "content": response,
            "model": model,
            "finish_reason": finish_reason,
            "truncated": finish_reason == "length",
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if result["truncated"]:
            log.warning(
                f"Geração truncada por limite de tokens "
                f"(modelo={model}, max_tokens={max_tokens}, "
                f"finish_reason=length)")
        else:
            # Resposta truncada não entra no cache: repetir a mesma
            # chamada não pode servir o documento cortado de novo.
            set_cache(key, json.dumps(result))
        return result

    except Exception as e:
        err_str = str(e)
        # Tratamento específico para rate limit (HTTP 429)
        if "429" in err_str or "rate_limit_exceeded" in err_str or "RateLimitError" in type(e).__name__:
            import re
            retry_match = re.search(r"try again in ([\d]+m[\d.]+s|[\d.]+s)", err_str, re.IGNORECASE)
            retry_info = retry_match.group(1) if retry_match else "alguns minutos"
            log.warning(f"Groq rate limit (429) — modelo={model} retry_in={retry_info}")
            raise RuntimeError(f"Limite diário de tokens atingido. Tente novamente em {retry_info}.") from e
        else:
            log.exception("Erro Groq")
            raise RuntimeError(f"Groq falhou: {e}") from e


def generate_response(messages: list, model: str = None,
                      temperature: float = None,
                      max_tokens: int = None) -> str:
    """Geração direta com um modelo específico (sem fallback).

    Compatibilidade: retorna só o texto. Quem precisa saber modelo,
    finish_reason ou truncamento usa generate_response_detailed.
    """
    return generate_response_detailed(
        messages, model, temperature=temperature,
        max_tokens=max_tokens)["content"]


def generate_with_fallback(messages: list, preferred_model: str = None) -> dict:
    """
    Tenta gerar usando uma lista de modelos em cascata e DECLARA o
    resultado: {content, requested_model, model_used, fallback_used,
    attempted_models, finish_reason, truncated, ...}.

    Fallback nunca é silencioso: log e resultado dizem qual modelo
    gerou. Modelos fracos para SDD (8b/9b) só entram se
    SDD_ALLOW_WEAK_FALLBACK=true; sem isso, se os modelos capazes
    falharem, o erro é declarado em vez de aprovar documento ruim.
    """
    requested_model = preferred_model or DEFAULT_MODEL
    models_to_try = []
    if requested_model in AVAILABLE_MODELS:
        models_to_try.append(requested_model)
    for m in MODEL_FALLBACK_PRIORITY:
        if m in models_to_try or m not in AVAILABLE_MODELS:
            continue
        if m in WEAK_MODELS and not ALLOW_WEAK_FALLBACK:
            log.warning(
                f"Fallback fraco não tentado: {m} "
                f"(defina SDD_ALLOW_WEAK_FALLBACK=true para permitir)")
            continue
        models_to_try.append(m)

    if not models_to_try:
        raise RuntimeError(
            f"Nenhum modelo disponível para geração "
            f"(solicitado: {requested_model}).")

    attempted_models = []
    last_error = None
    for model in models_to_try:
        attempted_models.append(model)
        try:
            log.info(f"Tentando modelo: {model}")
            result = dict(generate_response_detailed(messages, model))
        except Exception as e:
            log.warning(f"Falha no modelo {model}: {e}")
            last_error = e
            continue
        result.update({
            "requested_model": requested_model,
            "model_used": model,
            "fallback_used": model != requested_model,
            "attempted_models": list(attempted_models),
        })
        if result["fallback_used"]:
            log.warning(
                f"Fallback de modelo declarado: "
                f"solicitado={requested_model} usado={model} "
                f"tentativas={attempted_models}")
        return result

    weak_note = ""
    if not ALLOW_WEAK_FALLBACK:
        weak_note = (
            " Fallback para modelo fraco (8b/9b) não foi tentado: "
            "defina SDD_ALLOW_WEAK_FALLBACK=true para permitir.")
    raise RuntimeError(
        f"Todos os modelos capazes de gerar o SDD falharam "
        f"(tentados: {', '.join(attempted_models)}). "
        f"Último erro: {last_error}.{weak_note}")
