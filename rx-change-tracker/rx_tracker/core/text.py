"""글자 다듬기. 띄어쓰기나 대소문자만 다른 이름을 같은 것으로 본다."""

import unicodedata


def clean(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def match_key(text: str) -> str:
    """'시야 검사'와 '시야검사', 'spectralis oct'와 'SPECTRALIS OCT'는 같다. '24-2'와 '30-2'는 다르다."""
    return clean(text).replace(" ", "").casefold()
