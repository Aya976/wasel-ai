"""franco.py : Franco-Arabic (Egyptian Arabic typed with Latin letters and digits, like "3ayza ab3at tofa7").

The small chat model reads it badly, so code detects it and a separate, focused prompt turns it into English
first. The user still sees their own words, and the reply is in Arabic.
To support more words, add them to GLOSSARY.
"""
import os
import re
from functools import lru_cache

# Common words that are clearly Franco. Plain English never contains them.
_WORDS = set("""3ayez 3ayza 3ayz ayez ayza 3awez 3awza momken momkn ab3at ab3t ezay ezayak ezayek ezzay bkam bekam fein feen
3andoko 3andko 3andkom mawa3id ashtery ashtry alghi el3'y shokran delwa2ty 7aga 3agala tofa7 3arabeya""".split())
# A digit used as a letter inside a word (3ayez, ab3at, sa7by). "PS5", "2nd" and "3kg" do not count.
_DIGIT_LETTER = re.compile(r"\b(?!\d+(?:st|nd|rd|th|kg|km|cm|gb|tb|pm|am|egp|x|g|d)\b)[a-z]*[2375][a-z]{2,}\b|\b[a-z]{2,}[37][a-z]*\b")

GLOSSARY = ("3ayez/3ayza=I want; momken=can I / is it possible; ab3at=(I) send; a3raf=(I) know; ezay=how; a3mel=(I) do; "
            "fein=where; bkam=how much is; el=the; men=from; lel=to the; bta3i=my; 3andoko=do you have; mawa3id=hours/times; "
            "el shoghl=work; el tawsil=the delivery; el se3r=the price; tofa7=apples; moz=bananas; barfan=perfume; akl=food; "
            "lab=laptop; korsi=chair; 3agala=bicycle; ashtery=(I) buy; alghi=(I) cancel; talab=order; felos=money; shokran=thanks; "
            "ezayak/ezayek=hello, how are you")

PROMPT = """This is Egyptian Arabic written in Latin letters (Franco-Arabic). Dictionary: {glossary}
Translate the message into one plain English sentence. Keep names of places and numbers. Answer with the translation only.
Message: {text}
English:"""


def is_franco(text: str) -> bool:
    low = text.lower()
    if re.search("[\u0600-\u06ff]", low):
        return False
    return any(w in _WORDS for w in re.findall(r"[a-z0-9']+", low)) or bool(_DIGIT_LETTER.search(low))


@lru_cache(maxsize=1)
def _model():
    from langchain_ollama import ChatOllama
    return ChatOllama(model=os.getenv("WASEL_MODEL", "qwen3:4b-instruct"), temperature=0, num_ctx=8192)


def to_english(text: str) -> str:
    """The English meaning, or the text unchanged if the model is not available."""
    try:
        return str(_model().invoke(PROMPT.format(glossary=GLOSSARY, text=text)).content).strip() or text
    except Exception as error:
        print(f"franco translation failed: {type(error).__name__}: {error}")
        return text
