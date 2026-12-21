"""Estimate Standard-speed Codex credits for one model from raw CLI usage.

OpenAI Plus, Pro and Business rate card, checked 2026-12-16:
https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business
These estimates do not measure subscription allowance or actual charges.
"""
import math


# Credits per million uncached input, cached input and output tokens.
RATES = {
    'gpt-6.3-astra': (200, 10, 1000),
    'gpt-6.2-astra': (200, 10, 1000),
    'gpt-6.2-sol': (50, 2.5, 250),
    'gpt-6.1-sol': (50, 2.5, 250),
    'gpt-6.1-terra': (25, 1.25, 125),
    'gpt-6-astra': (250, 25, 1250),
    'gpt-6-sol': (50, 5, 250),
    'gpt-6-luna': (2.5, 0.25, 12.5),
    'gpt-5.6-luna': (5, 0.5, 30),
}


def estimate(model, usage):
    """Codex includes cache reads in input. An unknown estimate stays missing."""
    if not isinstance(model, str) or model not in RATES or not isinstance(usage, dict):
        return None
    counts = [usage.get(k) for k in ('input_tokens', 'cached_input_tokens', 'output_tokens')]
    if any(type(n) is not int or n < 0 for n in counts):
        return None
    total, cached, output = counts
    if cached > total:
        return None
    fresh_rate, cache_rate, output_rate = RATES[model]
    try:
        credits = ((total - cached) * fresh_rate + cached * cache_rate + output * output_rate) / 1_000_000
    except OverflowError:
        return None
    return credits if math.isfinite(credits) else None
