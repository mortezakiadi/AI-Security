"""A catalogue of AI service domains, and the company's approved list."""
from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Service:
    vendor: str
    product: str
    category: str  # "model API", "chat app" or "inference API"
    patterns: tuple


# Host name patterns. "openai.com" matches openai.com and any name ending in ".openai.com".
# A pattern with "*" is matched as a shell-style wildcard.
CATALOG = (
    Service("OpenAI", "OpenAI API", "model API", ("api.openai.com",)),
    Service("OpenAI", "ChatGPT", "chat app", ("chatgpt.com", "chat.openai.com")),
    Service("Anthropic", "Anthropic API", "model API", ("api.anthropic.com",)),
    Service("Anthropic", "Claude", "chat app", ("claude.ai",)),
    Service("Google", "Gemini API", "model API", ("generativelanguage.googleapis.com",)),
    Service("Google", "Gemini", "chat app", ("gemini.google.com",)),
    Service("Mistral AI", "Mistral API", "model API", ("api.mistral.ai",)),
    Service("Mistral AI", "Le Chat", "chat app", ("chat.mistral.ai",)),
    Service("Groq", "Groq API", "model API", ("api.groq.com",)),
    Service("OpenRouter", "OpenRouter", "model API", ("openrouter.ai",)),
    Service("Cohere", "Cohere API", "model API", ("api.cohere.com", "api.cohere.ai")),
    Service("DeepSeek", "DeepSeek API", "model API", ("api.deepseek.com",)),
    Service("DeepSeek", "DeepSeek chat", "chat app", ("chat.deepseek.com",)),
    Service("Hugging Face", "Inference API", "inference API",
            ("api-inference.huggingface.co", "router.huggingface.co")),
    Service("Perplexity", "Perplexity", "chat app", ("perplexity.ai",)),
    Service("Together AI", "Together API", "model API", ("api.together.xyz",)),
    Service("Replicate", "Replicate API", "inference API", ("api.replicate.com",)),
    Service("Fireworks AI", "Fireworks API", "model API", ("api.fireworks.ai",)),
    Service("xAI", "Grok API", "model API", ("api.x.ai",)),
    Service("AWS", "Bedrock runtime", "model API", ("bedrock-runtime.*.amazonaws.com",)),
    Service("Microsoft", "Azure OpenAI", "model API", ("*.openai.azure.com",)),
)


def host_matches(host: str, pattern: str) -> bool:
    host, pattern = host.lower().rstrip("."), pattern.lower()
    if "*" in pattern:
        return fnmatch.fnmatchcase(host, pattern)
    return host == pattern or host.endswith("." + pattern)


def lookup(host: str, catalog=CATALOG):
    for s in catalog:
        if any(host_matches(host, p) for p in s.patterns):
            return s
    return None


def load_approved(path) -> list:
    raw = yaml.safe_load(Path(path).read_text()) or {}
    return list(raw.get("approved", []))


def is_approved(host: str, approved) -> bool:
    return any(host_matches(host, a["pattern"]) for a in approved)
