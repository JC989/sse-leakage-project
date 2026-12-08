import argparse
import csv
import json
import random
from pathlib import Path
from sseleak.attack import accuracy, baseline_accuracy, closest_candidates, guess_keywords, reference_rates
from sseleak.search import SearchClient, lookup

#Save the unpadded attack's per-query guesses to a CSV.
# Run from the repo root:
# PYTHONPATH=src python scripts/export_query_guesses.py --data-dir data --out results/unpadded_query_guesses_seed0.csv
def load_json(path):
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def run(data_dir, query_seed, attack_seed):
    private_records = load_json(data_dir / "private.json")["records"]
    reference_records = load_json(data_dir / "reference.json")["records"]
    keywords = [entry["word"] for entry in load_json(data_dir / "vocabulary.json")["words"]]

    client = SearchClient()
    index = client.build_index(private_records)
    queries = keywords[:]
    random.Random(query_seed).shuffle(queries)

    query_ids, observed, truth = {}, {}, {}
    for keyword in queries:
        token = client.make_token(keyword)
        query_id = query_ids.setdefault(token, len(query_ids))
        observed[query_id] = len(lookup(index, token))
        truth[query_id] = keyword

    guesses, tie_count = guess_keywords(observed, len(private_records), reference_records, keywords, attack_seed)
    rates = reference_rates(reference_records, keywords)

    rows = []
    for query_id in sorted(truth):
        tied = closest_candidates(observed[query_id] / len(private_records), rates)
        rows.append({
            "query_id": query_id,
            "expected_keyword": truth[query_id],
            "guessed_keyword": guesses[query_id],
            "correct": int(guesses[query_id] == truth[query_id]),
            "observed_count": observed[query_id],
            "tied_candidates": len(tied),
            "expected_in_tied_set": int(truth[query_id] in tied),
        })
    summary = (accuracy(guesses, truth), baseline_accuracy(len(keywords)), tie_count)
    return rows, summary


def check_expected(rows, check_path):
    with check_path.open(newline="", encoding="utf-8") as file:
        theirs = {int(r["query_id"]): r["expected_keyword"] for r in csv.DictReader(file)}
    ours = {r["query_id"]: r["expected_keyword"] for r in rows}
    mismatched = sorted(q for q in ours if theirs.get(q) != ours[q])
    print(f"Check vs {check_path.name}: {len(theirs)} rows, {len(mismatched)} mismatched query IDs {mismatched[:10]}")


def main():
    parser = argparse.ArgumentParser(description="Save per-query guesses from the unpadded experiment.")
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="CSV file to write")
    parser.add_argument("--query-seed", type=int, default=0)
    parser.add_argument("--attack-seed", type=int, default=0)
    parser.add_argument("--check", type=Path, help="Optional CSV of query_id,expected_keyword to compare against")
    args = parser.parse_args()

    rows, (acc, baseline, tie_count) = run(args.data_dir, args.query_seed, args.attack_seed)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    correct = sum(r["correct"] for r in rows)
    print(f"Query seed: {args.query_seed}, attack seed: {args.attack_seed}")
    print(f"Attack accuracy: {acc:.3f} (baseline {baseline:.3f}, ties {tie_count})")
    print(f"Rows: {len(rows)}, correct by row: {correct}, "
          f"expected keyword in tied set: {sum(r['expected_in_tied_set'] for r in rows)}")
    print(f"Saved {args.out}")
    if args.check:
        check_expected(rows, args.check)


if __name__ == "__main__":
    main()
