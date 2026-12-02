from functools import lru_cache

from langchain_ollama import ChatOllama, OllamaEmbeddings

from . import config


@lru_cache
def llm_rapido() -> ChatOllama:
    return ChatOllama(
        model=config.MODELO_RAPIDO,
        base_url=config.OLLAMA_URL,
        temperature=0,
        num_ctx=config.NUM_CTX,
    )


@lru_cache
def llm_principal() -> ChatOllama:
    return ChatOllama(
        model=config.MODELO_PRINCIPAL,
        base_url=config.OLLAMA_URL,
        temperature=0.2,
        top_p=0.8,
        num_ctx=config.NUM_CTX,
    )


@lru_cache
def embeddings() -> OllamaEmbeddings:
    return OllamaEmbeddings(
        model=config.MODELO_EMBEDDINGS,
        base_url=config.OLLAMA_URL,
        num_ctx=config.NUM_CTX,
    )
