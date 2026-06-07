from __future__ import annotations

from difflib import SequenceMatcher

from src.utils import normalize_topic


def token_jaccard(left: str, right: str) -> float:
    left_tokens = set(normalize_topic(left).split())
    right_tokens = set(normalize_topic(right).split())
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def text_similarity(left: str, right: str) -> float:
    normalized_left = normalize_topic(left)
    normalized_right = normalize_topic(right)
    if not normalized_left or not normalized_right:
        return 0.0
    sequence = SequenceMatcher(None, normalized_left, normalized_right).ratio()
    return max(sequence, token_jaccard(normalized_left, normalized_right))


def most_similar(text: str, choices: list[str]) -> tuple[float, str]:
    if not choices:
        return 0.0, ""
    scored = [(text_similarity(text, choice), choice) for choice in choices]
    return max(scored, key=lambda item: item[0])
