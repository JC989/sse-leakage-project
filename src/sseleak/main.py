import argparse
import csv
import json
import random
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, pstdev

from sseleak.attack import accuracy, baseline_accuracy, guess_keywords, match_keywords
from sseleak.search import EncryptedIndex, SearchClient, lookup

PADDING_BLOCK_SIZES = (None, 5, 10, 25, 50)
REF_OVERLAPS = (0.0, 0.25, 0.5, 0.75, 1.0)
ATTACK_SEEDS = (0, 1, 2, 3, 4)
OVERLAP_SEED = 0


@dataclass
class QueryResults:
    observed: dict[int, int]
    truth: dict[int, str]
    storage_bytes: int
    bandwidth_bytes: int


def load_json(path):
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def reference_with_overlap(private_records, reference_records, fraction):
    """Replace a seeded sample of reference positions with sampled private records."""
    count = round(fraction * len(private_records))
    if count > len(reference_records):
        raise ValueError("requested private overlap exceeds the size of the reference collection")
    rng = random.Random(OVERLAP_SEED)
    private_order = rng.sample(range(len(private_records)), len(private_records))
    reference_order = rng.sample(range(len(reference_records)), len(reference_records))
    records = reference_records.copy()
    for source, destination in zip(private_order[:count], reference_order[:count]):
        records[destination] = private_records[source]
    return records


def observe_queries(client: SearchClient, index: EncryptedIndex, queries: list[str]) -> QueryResults:
    storage_bytes = sum(
        len(token) + sum(map(len, entries)) for token, entries in index.items()
    )
    bandwidth_bytes = 0
    # Query IDs keep the evaluation reproducible across independently generated keys.
    query_ids, observed, truth = {}, {}, {}
    for keyword in queries:
        token = client.make_token(keyword)
        query_id = query_ids.setdefault(token, len(query_ids))
        encrypted_ids = lookup(index, token)
        bandwidth_bytes += sum(map(len, encrypted_ids))
        observed[query_id] = len(encrypted_ids)
        truth[query_id] = keyword
    return QueryResults(observed, truth, storage_bytes, bandwidth_bytes)


def evaluate(results, reference_records, keywords, n_private, seed, padding_block_size):
    guesses, tie_count = guess_keywords(
        results.observed, n_private, reference_records, keywords, seed, padding_block_size
    )
    matches = match_keywords(
        results.observed, n_private, reference_records, keywords, seed, padding_block_size
    )
    return {
        "independent_accuracy": accuracy(guesses, results.truth),
        "hungarian_accuracy": accuracy(matches, results.truth),
        "independent_ties": tie_count,
    }


def overhead(measured, unpadded):
    return (measured - unpadded) / unpadded if unpadded else 0.0


def plot_accuracy(rows, overhead_column, destination):
    # Use a noninteractive backend so sweeps also run on headless machines.
    from matplotlib import use

    use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.ticker import PercentFormatter

    overlaps = sorted({row["ref_overlap"] for row in rows})
    columns = min(3, len(overlaps))
    figure, axes = plt.subplots(
        (len(overlaps) + columns - 1) // columns,
        columns,
        figsize=(4.2 * columns, 3.6 if len(overlaps) <= 3 else 6.4),
        sharex=True,
        sharey=True,
        layout="constrained",
        squeeze=False,
    )
    for overlap, axis in zip(overlaps, axes.flat):
        groups = {}
        for row in rows:
            if row["ref_overlap"] == overlap:
                groups.setdefault(row["padding_block_size"], []).append(row)
        ordered_groups = sorted(groups.values(), key=lambda group: group[0][overhead_column])
        x_values = [group[0][overhead_column] for group in ordered_groups]
        for column, label, color, marker in (
            ("independent_accuracy", "Independent", "#126a86", "o"),
            ("hungarian_accuracy", "Hungarian", "#a14412", "s"),
        ):
            scores = [[row[column] for row in group] for group in ordered_groups]
            axis.errorbar(
                x_values, [mean(values) for values in scores],
                yerr=[pstdev(values) for values in scores], color=color,
                marker=marker, capsize=3, label=label,
            )
        axis.axhline(rows[0]["baseline_accuracy"], color="#606060", linestyle="--", label="Baseline")
        axis.set_title(f"{overlap:.0%} reference overlap")
        axis.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        axis.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        axis.grid(alpha=0.2)
    for index in range(len(overlaps), axes.size):
        axes.flat[index].set_visible(False)
        axes.flat[index - columns].tick_params(labelbottom=True)

    label = overhead_column.replace("_", " ").capitalize()
    figure.supxlabel(f"{label} relative to unpadded")
    figure.supylabel("Keyword recovery accuracy")
    handles, labels = axes.flat[0].get_legend_handles_labels()
    figure.legend(
        handles, labels, loc="outside upper center", ncol=3, frameon=False,
        title=f"Keyword recovery vs. {label.lower()}", title_fontsize="large",
    )
    figure.savefig(destination, dpi=160)
    plt.close(figure)


def save_sweep(rows, results_dir):
    results_dir.mkdir(parents=True, exist_ok=True)
    with (results_dir / "padding_sweep.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for metric in ("storage_overhead", "bandwidth_overhead"):
        plot_accuracy(rows, metric, results_dir / f"accuracy_vs_{metric}.png")


def padding_size(text):
    if text.lower() == "none":
        return None
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value < 1:
        raise argparse.ArgumentTypeError("padding size must be a positive integer or none")
    return value


def main():
    parser = argparse.ArgumentParser(description="Run the encrypted search experiment.")
    parser.add_argument("--data-dir", type=Path, required=True, help="Folder containing the generated JSON files")
    parser.add_argument("--query-seed", type=int, default=0, help="Seed for query order")
    seeds = parser.add_mutually_exclusive_group()
    seeds.add_argument("--attack-seed", type=int, help="Seed for resolving attack ties")
    seeds.add_argument("--attack-seeds", nargs="+", type=int, help="Seeds for a sweep")
    padding = parser.add_mutually_exclusive_group()
    padding.add_argument("--padding-block-size", type=padding_size, default=argparse.SUPPRESS,
                         help="Round nonempty result counts to this multiple")
    padding.add_argument("--padding-block-sizes", nargs="+", type=padding_size, help="Sweep sizes, using none for no padding")
    parser.add_argument(
        "--ref-overlap", type=float, choices=REF_OVERLAPS,
        help="Fraction of private records to substitute into the reference collection",
    )
    parser.add_argument("--sweep", action="store_true", help="Save a CSV and overhead plots for all settings")
    parser.add_argument("--results-dir", type=Path, default=Path("results"), help="Output folder for sweeps")
    args = parser.parse_args()
    if not args.sweep and (args.padding_block_sizes or args.attack_seeds):
        parser.error("--padding-block-sizes and --attack-seeds require --sweep")

    try:
        private_data = load_json(args.data_dir / "private.json")
        reference_data = load_json(args.data_dir / "reference.json")
        vocabulary_data = load_json(args.data_dir / "vocabulary.json")
    except FileNotFoundError as error:
        parser.error(f"Missing data file: {error.filename}. Run the data generator first.")

    private_records = private_data["records"]
    reference_records = reference_data["records"]
    keywords = [entry["word"] for entry in vocabulary_data["words"]]
    if not private_records or not reference_records or not keywords:
        parser.error("the private records, reference records, and vocabulary must each be nonempty")

    overlaps = REF_OVERLAPS if args.sweep else (0.0,)
    if args.ref_overlap is not None:
        overlaps = (args.ref_overlap,)
    try:
        references = {
            overlap: reference_with_overlap(private_records, reference_records, overlap)
            for overlap in overlaps
        }
    except ValueError as error:
        parser.error(str(error))

    sizes = args.padding_block_sizes or (PADDING_BLOCK_SIZES if args.sweep else (None,))
    if hasattr(args, "padding_block_size"):
        sizes = (args.padding_block_size,)
    attack_seeds = (args.attack_seed if args.attack_seed is not None else 0,)
    if args.sweep and args.attack_seed is None:
        attack_seeds = args.attack_seeds or ATTACK_SEEDS

    queries = keywords[:]
    random.Random(args.query_seed).shuffle(queries)
    client = SearchClient()
    measurements = {}
    for size in dict.fromkeys((None, *sizes)):
        index = client.build_index(private_records, padding_block_size=size)
        measurements[size] = observe_queries(client, index, queries)
    unpadded = measurements[None]

    private_metadata = private_data.get("metadata", {})
    reference_metadata = reference_data.get("metadata", {})
    rows = []
    for size in dict.fromkeys(sizes):
        results = measurements[size]
        for overlap, reference in references.items():
            for seed in dict.fromkeys(attack_seeds):
                rows.append({
                    "padding_block_size": size if size is not None else "none",
                    "ref_overlap": overlap,
                    "overlap_seed": OVERLAP_SEED,
                    "query_seed": args.query_seed,
                    "attack_seed": seed,
                    "private_seed": private_metadata.get("seed"),
                    "reference_seed": reference_metadata.get("seed"),
                    "vocab_seed": vocabulary_data.get("metadata", {}).get("vocab_seed"),
                    "zipf": private_metadata.get("settings", {}).get("zipf", False),
                    "private_records": len(private_records),
                    "reference_records": len(reference),
                    "candidate_keywords": len(keywords),
                    "queries": len(queries),
                    "distinct_tokens": len(results.observed),
                    "storage_bytes": results.storage_bytes,
                    "bandwidth_bytes": results.bandwidth_bytes,
                    "storage_overhead": overhead(results.storage_bytes, unpadded.storage_bytes),
                    "bandwidth_overhead": overhead(results.bandwidth_bytes, unpadded.bandwidth_bytes),
                    "baseline_accuracy": baseline_accuracy(len(keywords)),
                    **evaluate(results, reference, keywords, len(private_records), seed, size),
                })

    if args.sweep:
        save_sweep(rows, args.results_dir)
        print(f"Saved {len(rows)} sweep runs and two plots to {args.results_dir}")
    else:
        row = rows[0]
        print(f"Private records: {row['private_records']}, reference records: {row['reference_records']}, candidate keywords: {row['candidate_keywords']}")
        print(f"Query seed: {row['query_seed']}, attack seed: {row['attack_seed']}, queries: {row['queries']}, distinct tokens: {row['distinct_tokens']}")
        print(f"Padding block size: {row['padding_block_size']}, reference overlap: {row['ref_overlap']:.0%}")
        print(f"Index storage: {row['storage_bytes']:,} bytes ({row['storage_overhead']:+.1%} vs. unpadded)")
        print(f"Query bandwidth: {row['bandwidth_bytes']:,} bytes ({row['bandwidth_overhead']:+.1%} vs. unpadded)")
        print(f"Independent accuracy: {row['independent_accuracy']:.3f} (ties {row['independent_ties']})")
        print(f"Hungarian accuracy: {row['hungarian_accuracy']:.3f} (baseline {row['baseline_accuracy']:.3f})")


if __name__ == "__main__":
    main()
