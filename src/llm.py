import os
import httpx

from .prompts import RETRY
from .inference import bounded


def model(name, default):
    from langchain_ollama import ChatOllama

    return ChatOllama(
        base_url="http://127.0.0.1:11434",
        num_ctx=4096,
        keep_alive="5m",
        client_kwargs={"timeout": 90},
        num_predict=768,
        model=os.getenv(name) or default,
        temperature=0,
    )


def get_llm():
    return model("LLM_MODEL", "llama3.2:3b")


def get_fallback_llm():
    return model("FALLBACK_MODEL", "llama3.2:latest")


def structured(schema, prompt, notes, check=lambda value: None, fallback=True):
    for factory in [get_llm, get_llm] + ([get_fallback_llm] if fallback else []):
        try:
            client = factory()
            if hasattr(client, "num_predict"):
                client.num_predict = {
                    "SearchPlan": 320,
                    "BriefPlan": 64,
                    "ClarityCheck": 192,
                }.get(schema.__name__, 768)
            runnable = client.with_structured_output(schema, method="json_schema")
            value = bounded(
                lambda: runnable.invoke(prompt),
                75 if schema.__name__ == "BatchAnalysis" else 35,
            )
            if not isinstance(value, schema):
                raise ValueError("Missing structured response")
            check(value)
            return value
        except Exception as exc:
            reason = (
                str(exc)[:400] if isinstance(exc, ValueError) else type(exc).__name__
            )
            notes.append(f"{schema.__name__} failed: {type(exc).__name__}")
            if isinstance(
                exc, (httpx.TimeoutException, httpx.ConnectError, ConnectionError)
            ):
                break
            prompt += "\n" + RETRY.format(error=reason)
    return None
