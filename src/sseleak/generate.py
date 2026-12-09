import argparse
import json
import math
import random
from pathlib import Path

SETTINGS = {
    "vocab_size": 200,
    "tiers": [
        {"name": "common", "n_words": 10, "tier_total": 0.7},
        {"name": "medium", "n_words": 50, "tier_total": 0.2},
        {"name": "rare", "n_words": 140, "tier_total": 0.1},
    ],
    "private": 500,
    "reference": 500,
    "record_len_min": 5,
    "record_len_max": 15,
    "private_seed": 5320,
    "reference_seed": 3197,
}


def build_vocabulary(words, vocab_seed, zipf):
    assert len(words) == len(set(words)) == SETTINGS["vocab_size"]
    ranked = words[:]
    random.Random(vocab_seed).shuffle(ranked)
    vocabulary = []
    start = 0
    for tier in SETTINGS["tiers"]:
        end = start + tier["n_words"]
        tier_words = ranked[start:end]
        start = end
        if zipf:
            rank_weights = [1 / rank for rank in range(1, len(tier_words) + 1)]
            total_weight = sum(rank_weights)
            weights = [tier["tier_total"] * weight / total_weight for weight in rank_weights]
        else:
            weights = [tier["tier_total"] / len(tier_words)] * len(tier_words)
        vocabulary.extend(
            {"word": word, "tier": tier["name"], "prob": weight}
            for word, weight in zip(tier_words, weights)
        )
    return vocabulary


def sample_unique(rng, k, vocabulary):
    keys = [
        (math.log(1.0 - rng.random()) / entry["prob"], entry["word"])
        for entry in vocabulary
    ]
    keys.sort(reverse=True)
    return [word for _, word in keys[:k]]


def generate_records(seed, n, vocabulary):
    rng = random.Random(seed)
    records = []
    for _ in range(n):
        k = rng.randint(SETTINGS["record_len_min"], SETTINGS["record_len_max"])
        records.append(sample_unique(rng, k, vocabulary))
    return records


def dump(path, data):
    with path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)


def main():
    parser = argparse.ArgumentParser(description="Generate reproducible synthetic search records.")
    parser.add_argument("--out-dir", type=Path, default=Path("."), help="Directory for generated JSON")
    parser.add_argument("--zipf", action="store_true", help="Use inverse-rank weights within each tier")
    args = parser.parse_args()

    with Path(__file__).with_name("vocab.json").open(encoding="utf-8") as file:
        source = json.load(file)
    vocab_seed = source["metadata"]["vocab_seed"]
    vocabulary = build_vocabulary(source["words"], vocab_seed, args.zipf)
    settings = {**SETTINGS, "zipf": True} if args.zipf else SETTINGS
    metadata = {"vocab_seed": vocab_seed, "settings": settings}

    args.out_dir.mkdir(parents=True, exist_ok=True)
    dump(args.out_dir / "vocabulary.json", {"metadata": metadata, "words": vocabulary})
    for dataset in ("private", "reference"):
        seed = SETTINGS[f"{dataset}_seed"]
        dump(args.out_dir / f"{dataset}.json", {
            "metadata": {"dataset": dataset, "seed": seed, **metadata},
            "records": generate_records(seed, SETTINGS[dataset], vocabulary),
        })


if __name__ == "__main__":
    main()
