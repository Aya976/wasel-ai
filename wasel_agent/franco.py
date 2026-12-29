"""franco.py : Franco-Arabic (Egyptian Arabic typed with Latin letters and digits, like "3ayza ab3at tofa7").

The small chat model reads it badly, so code detects it and a separate, focused prompt turns it into English
first. The user still sees their own words, and the reply is in Arabic.
A message with a word we don't know is not guessed at: the user is asked to write in Arabic or English.
To support more words, add them to GLOSSARY (with their meaning).
"""
import json
import os
import re
from functools import lru_cache
from pathlib import Path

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

# Every word a Franco message may contain: the dictionary above, the Franco words, and these. A message with any
# other word is not translated (the model would guess); the user is asked to write in Arabic or English instead.
_EXTRA = """a i an el al le li lel fel fi f w we wa ana enta enti howa hya de da di dah dol eh ya ma men mn min ala 3ala 3la ma3 m3
  bas bs kda keda law lw lazem lazm mesh msh mafish fih feeh fe maya 3andi 3andy bta3 bta3y bta3ty ely elly ali
  meen emta leh laa aywa ah ok okay plz please hi hello salam sah tab tayeb kaman 7aga haga 7agat shwaya awy awi
  bitaa el- kam ad eh 2ad momkn mmkn ayz 3yz 3ayz 3ayza 3yza ab3t ab3tha ab3tu aghayar a8ayar aghyar alghy elghy
  3enwan 3nwan makan mkan delivery deliver order mobile laptop phone cancel change price track support email
  photo pdf app website code otp wasel rakam rqam sa3a yom bokra ennaharda delwa2ty dlw2ty ashofo a3ml a3mel
  3amel wasal wasl yewsal ywsal tawsil tawseel est2bal receiver sender wara2 ketab kotob hdoom lebs shanta""".split()

UNKNOWN_REPLY = ("Please write your message in Arabic or English.\n"
                 "من فضلك اكتب رسالتك بالعربي أو بالإنجليزي.")


@lru_cache(maxsize=1)
def _known() -> frozenset:
    words = set(_WORDS) | set(_EXTRA)
    for entry in GLOSSARY.split("; "):
        words.update(re.findall(r"[a-z0-9']+", entry.split("=")[0]))
    places = json.loads(Path(__file__).with_name("map_data.json").read_text(encoding="utf-8"))["places"]
    for place in places.values():
        for name in [place["name"]["en"], place.get("address", ""), *place.get("aliases", [])]:
            words.update(re.findall(r"[a-z0-9']+", name.lower()))
    return frozenset(words)


def unknown_words(text: str) -> list[str]:
    """The words of a Franco message that are not in our lists. Numbers (order 1003, 3kg) are fine."""
    return [w for w in re.findall(r"[a-z0-9']+", text.lower())
            if not re.fullmatch(r"\d+(?:st|nd|rd|th|kg|km|cm|egp|x)?", w) and w not in _known()]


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
