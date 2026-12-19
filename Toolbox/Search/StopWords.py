"""Shared lexical baseline; each consumer owns its domain-specific exceptions."""
from pathlib import Path

ENGLISH_LEXICAL_STOP_WORDS_FILE = "english_lexical_stop_words.txt"
ENGLISH_LEXICAL_STOP_WORDS = frozenset(
    Path(__file__).with_name(ENGLISH_LEXICAL_STOP_WORDS_FILE).read_text(encoding="utf-8").split()
)
