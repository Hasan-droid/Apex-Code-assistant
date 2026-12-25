import json
import re

import chromadb
from rank_bm25 import BM25Okapi

from src.common.embeddings import embed
from src.config import INDEX_DIR


def load_json(name):
    with open(f"{INDEX_DIR}/{name}.json", encoding="utf-8") as f:
        return json.load(f)


CHUNKS = load_json("chunks")
RELATIONS = load_json("relations")
COLLECTION = chromadb.PersistentClient(path=f"{INDEX_DIR}/chroma").get_collection("schema")


# tokenize text into words, splitting on underscores and lowercasing
def tokenize(text):
    tokens = []
    for word in re.findall(r"\w+", text.lower()):
        tokens.append(word)
        if "_" in word:
            # split on underscores and add the parts as separate tokens
            tokens.extend(word.split("_"))
    return tokens


def bm25_search(question, allowed, k=5):
    candidates = [chunk for chunk in CHUNKS if chunk["owner"] in allowed]
    bm25 = BM25Okapi([tokenize(c["text"]) for c in candidates])
    scores = bm25.get_scores(tokenize(question))
    ranked = sorted(zip(candidates, scores), key=lambda pair: pair[1], reverse=True)
    #("APPOINTMENTS", 1.4)
    #----------

    return [chunk["id"] for chunk, score in ranked[:k] if score > 0]


def vector_search(question, allowed, k=5):
    result = COLLECTION.query(
        query_embeddings=embed([question]),
        n_results=k,
        where={"owner": {"$in": allowed}},
    )
    return result["ids"][0]


def rrf(rankings, k=60):
    scores = {}
    for ranking in rankings:
        for position, chunk_id in enumerate(ranking):
            scores[chunk_id] = scores.get(chunk_id, 0) + 1 / (k + position + 1)
    return sorted(scores, key=scores.get, reverse=True)


def expand_fk(ids, allowed):
    expanded = list(ids)
    for chunk_id in ids:
        for neighbor in RELATIONS.get(chunk_id, []):
            if neighbor.split(".")[0] in allowed and neighbor not in expanded:
                expanded.append(neighbor)
    return expanded


def retrieve(question, allowed, top_k=2):
    fused = rrf([bm25_search(question, allowed), vector_search(question, allowed)])
    ids = expand_fk(fused[:top_k], allowed)
    by_id = {c["id"]: c for c in CHUNKS}
    return [by_id[i] for i in ids]


if __name__ == "__main__":
    both = ["CLINIC", "PHARMACY"]
    for q in ["مواعيد المريض مع اسم الطبيب", "what does PKG_APPOINTMENTS do?", "الأدوية الموصوفة لمريض"]:
        print(q, "->", [c["id"] for c in retrieve(q, both)])
    print("CLINIC only ->", [c["id"] for c in retrieve("الأدوية الموصوفة لمريض", ["CLINIC"])])
    print("BM25 only ->", bm25_search("مواعيد المريض مع اسم الطبيب", both))