"""Два простых метода, которые нейросеть должна превзойти.

- keywords: шаблоны, написанные вручную для каждого аспекта (шаблон жалобы и шаблон похвалы);
- tfidf: TF-IDF по словам и парам слов + логистическая регрессия для каждого аспекта (3 класса), обученная на той же
  разметке учителей, что и ученик (hard: только qwen; soft: консенсус учителей).
Пишет data/work/eval/predictions/<метод>.jsonl: по одному классу на аспект для каждого отзыва контрольной выборки.
"""

import json
import re

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.multiclass import OneVsRestClassifier

from ml.common import ASPECTS, ROOT, read_jsonl

GPU = ROOT / "data" / "work" / "gpu"
OUT = ROOT / "data" / "work" / "eval" / "predictions"

NEG = {
    "bugs": r"\b(bug|bugs|buggy|glitch\w*|crash\w*|freez\w*|broken game|save (?:file )?(?:corrupt|lost))",
    "launch": r"(won'?t (?:load|start|work|install|play|boot)|doesn'?t (?:load|start|work|install)|not compatible|incompatib|region lock|activation|wouldn'?t (?:load|play|work))",
    "online": r"\b(servers?|online|multiplayer|matchmaking|lag\w*|disconnect\w*)\b.*\b(bad|down|terrible|dead|shut|issue|problem|never)",
    "gameplay": r"\b(boring|not fun|repetitive|tedious|frustrating gameplay|too hard|too easy|dull)\b",
    "content": r"\b(too short|short game|beat it in|not much content|lack of content|only \d+ (?:levels|hours))",
    "graphics": r"\b(bad|poor|terrible|ugly|outdated) (?:graphics|visuals|sound|audio)|frame ?rate|\bfps\b|low res",
    "story": r"\b(bad|weak|terrible|boring|stupid) (?:story|plot|ending|writing|characters)",
    "controls": r"\b(bad|terrible|awkward|clunky|unresponsive|horrible) (?:controls?|camera)|controls? (?:are|is) (?:bad|terrible|awkward|clunky)",
    "value": r"\b(overpriced|not worth|waste of money|too expensive|rip ?off)\b",
    "monetization": r"\b(microtransactions?|loot ?box\w*|pay to win|p2w|season pass)\b",
    "durability": r"\b(stopped working|broke|broken|died|defective|drift\w*|cheap(?:ly)? made|fell apart|dead on arrival)\b",
    "usability": r"\b(uncomfortable|hard to (?:use|set ?up|connect)|won'?t (?:pair|connect)|too (?:heavy|small|big)|hurts)\b",
    "delivery": r"\b(damaged (?:box|case|package)|arrived (?:late|damaged|broken)|shipping (?:was|took)|never arrived|packaging)\b",
    "listing": r"\b(not as described|wrong (?:item|version|region)|counterfeit|fake|used not new|missing (?:code|parts|manual)|code (?:didn'?t|doesn'?t|did not) work)",
    "support": r"\b(customer (?:service|support)|warranty|refund|return(?:ed)? it|tech support)\b",
    "appearance": r"\b(ugly|looks cheap|cheap looking|color is off|scratches easily|fingerprint)\b",
}
POS = {
    "gameplay": r"\b(fun|addictive|great game|love this game|enjoy\w*|awesome game|best game)\b",
    "graphics": r"\b(great|beautiful|amazing|stunning|good) (?:graphics|visuals|sound|music|soundtrack)",
    "story": r"\b(great|amazing|good|wonderful) (?:story|plot|characters|writing)",
    "value": r"\b(great (?:price|value|deal)|worth (?:it|every)|good price|bargain|cheap and)\b",
    "durability": r"\b(well made|sturdy|durable|solid build|good quality|great quality|holds up)\b",
    "usability": r"\b(comfortable|easy to (?:use|set ?up|install|connect)|fits (?:perfectly|well|great))\b",
    "delivery": r"\b(fast shipping|arrived (?:quickly|early|on time|fast)|quick delivery)\b",
    "content": r"\b(lots of content|hours of (?:fun|gameplay)|long game|so much to do)\b",
    "controls": r"\b(great|tight|responsive|easy) controls?\b",
    "appearance": r"\b(looks (?:great|nice|good|awesome|amazing)|beautiful design|nice colou?r)\b",
}


def keywords(rows):
    out = []
    for r in rows:
        t = r["text"].lower()
        out.append([1 if a in NEG and re.search(NEG[a], t) else 2 if a in POS and re.search(POS[a], t) else 0
                    for a in ASPECTS])
    return out


def tfidf(train, control, target):
    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_features=100_000, sublinear_tf=True)
    x_train, x_control = vec.fit_transform([r["text"] for r in train]), vec.transform([r["text"] for r in control])
    preds = np.zeros((len(control), len(ASPECTS)), dtype=int)
    for a in range(len(ASPECTS)):
        y = np.array([r[target][a] for r in train])
        if len(set(y)) < 2:
            continue
        clf = OneVsRestClassifier(LogisticRegression(solver="liblinear", C=4.0, class_weight="balanced"))
        clf.fit(x_train, y)
        preds[:, a] = clf.predict(x_control)
    return preds.tolist()


def save(name, control, preds):
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / f"{name}.jsonl", "w") as f:
        for r, p in zip(control, preds):
            f.write(json.dumps({"id": r["id"], "classes": p}) + "\n")
    print(name, "saved")


def main():
    train, control = read_jsonl(GPU / "train.jsonl"), read_jsonl(GPU / "control.jsonl")
    save("keywords", control, keywords(control))
    save("tfidf-qwen", control, tfidf(train, control, "hard"))
    save("tfidf-consensus", control, tfidf(train, control, "consensus"))


if __name__ == "__main__":
    main()
