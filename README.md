# What Can Encrypted Searches Reveal?

**CSC 38000 Computer Security**  
The City College of New York | Fall 2026  
Final Research Project

[![Contributors][contributors-shield]][contributors-url]
[![License][license-shield]][license-url]

This Python project measures how accurately a server can infer search keywords from encrypted result counts and reference records. It compares independent frequency guessing with one-to-one Hungarian matching and measures the storage and bandwidth costs of padding.


## Project Versions

The experiments presented in our final report and classroom
presentation were conducted using commit
[`ac297bd`](https://github.com/JC989/sse-leakage-project/tree/ac297bd).

The current main branch includes subsequent enhancements to
the encryption implementation, experimental framework, and
performance measurements.

Readers should refer to the corresponding version when
reviewing the reported experimental results.


## Tech Stack

[![Python][Python]][Python-url]
[![NumPy][NumPy]][NumPy-url]
[![SciPy][SciPy]][SciPy-url]
[![pandas][pandas]][pandas-url]
[![Matplotlib][Matplotlib]][Matplotlib-url]
[![pytest][pytest]][pytest-url]

## Setup

From the repository root, create and activate a virtual environment.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Generate the Data

```bash
PYTHONPATH=src python -m sseleak.generate --out-dir data
```

The generator uses the checked-in `src/sseleak/vocab.json` as input. It writes these files to the output directory.

| File | Contents |
|---|---|
| `private.json` | 500 private records for the search system |
| `reference.json` | 500 separately generated records for the attacker |
| `vocabulary.json` | Candidate words, sampling weights, and generation settings |

Each record contains 5–15 unique words. The collections use the same sampling distribution and different saved seeds. The default gives words within each tier equal weights. Add `--zipf` to use inverse-rank weights within each tier while preserving the tier's total weight. Either setting is reproducible. Attack reference rates are measured from the generated records as the fraction containing each word.

## Current Scope

`SearchClient` derives separate HMAC-SHA256 token and AES-GCM encryption keys from a random master key. It encrypts each four-byte, big-endian record ID with a fresh nonce and authenticates the corresponding token as associated data. The server's `lookup(index, token)` returns encrypted postings, and `client.decrypt_ids(entries, token)` verifies the token binding and returns the real IDs.

Optional padding rounds every nonempty posting list up to a multiple of the block size. Dummy entries use a reserved four-byte marker and have the same ciphertext length as real entries. Missing keywords return empty lists.

The experiment queries each candidate once. Both attacks receive the observed response counts, reference records, candidate vocabulary, and private record count. When the padding block size is known and greater than one, the attacks estimate the rate of a nonempty result as `(count - block_size / 2) / private_record_count`. Empty results retain a rate of zero. Independent guessing chooses the nearest reference rate for each token, breaking ties with a seed. Hungarian matching minimizes the total absolute rate distance while assigning each candidate at most once. The evaluator scores both methods against the true keywords and reports the `1 / candidate_count` baseline.

Storage sums the byte lengths of all indexed tokens and encrypted postings. Query bandwidth sums all encrypted bytes returned by lookup, including repeated responses if a query repeats. The overhead metrics express the increase relative to the unpadded run. Both measurements count the encrypted payload, including AES-GCM nonces and tags.

## Run the Experiment

```bash
PYTHONPATH=src python -m sseleak.main --data-dir data --padding-block-size 10 --ref-overlap 0.25
```

Omit `--padding-block-size` for unpadded results. The allowed reference overlaps are `0.0`, `0.25`, `0.5`, `0.75`, and `1.0`. The experiment rounds the requested fraction of private records to a whole record count and replaces that many randomly selected reference records with a seeded sample of private records. The reference collection keeps its original size. With the default equal-sized collections, full overlap makes the reference and private collections contain the same records.

```bash
PYTHONPATH=src python -m sseleak.main --data-dir data --sweep
```

The default sweep runs unpadded, 5, 10, 25, and 50 at all five overlap levels and attack seeds 0–4. Use `--padding-block-sizes none 5 25`, `--attack-seeds 0 1 2`, or `--ref-overlap 0.5` to select a subset. Use `--query-seed` to change the query order. The overlap sample is fixed across attack seeds.

The default output directory is `results/`. Override it with `--results-dir`.

- `padding_sweep.csv` has one row per padding, overlap, and attack seed combination, with both accuracies, the independent tie count, and measured bytes and overhead fractions.
- `accuracy_vs_storage_overhead.png` and `accuracy_vs_bandwidth_overhead.png` show mean accuracy and one standard deviation across attack seeds for each overlap level.

The checked-in sweep uses records generated with `--zipf`.

## Testing

```bash
PYTHONPATH=src pytest
```

## Limitations

- **Synthetic Data:** The generated records may not fully
  capture the complexity and variability of real-world datasets.

- **Experimental Environment:** The prototype runs locally.
  Measurements exclude network latency, communication protocol
  overhead, and serialization costs.

- **Performance Evaluation:** The evaluation focuses on storage
  and response sizes. Computational overhead, memory usage,
  and search latency were not measured.

- **Generalizability:** The findings are specific to the datasets,
  configurations, and experimental conditions evaluated.

## Team

<table align="center">
  <tr>
    <td align="center" width="25%"><a href="https://github.com/JC989"><img src="https://github.com/JC989.png?size=200" width="100" alt="JeanCarlo Chajon"></a></td>
    <td align="center" width="25%"><a href="https://github.com/ditto-d"><img src="https://github.com/ditto-d.png?size=200" width="100" alt="ditto-d"></a></td>
    <td align="center" width="25%"><a href="https://github.com/Darxware"><img src="https://github.com/Darxware.png?size=200" width="100" alt="Darxware"></a></td>
    <td align="center" width="25%"><a href="https://github.com/isaia1a"><img src="https://github.com/isaia1a.png?size=200" width="100" alt="isaia1a"></a></td>
  </tr>
  <tr>
    <td align="center"><b>JC989</b></td>
    <td align="center"><b>ditto-d</b></td>
    <td align="center"><b>Darxware</b></td>
    <td align="center"><b>isaia1a</b></td>
  </tr>
  <tr>
    <td align="center"><a href="https://github.com/JC989"><img src="https://img.shields.io/badge/GitHub-181717?style=flat&logo=github&logoColor=white" alt="JC989 on GitHub"></a></td>
    <td align="center"><a href="https://github.com/ditto-d"><img src="https://img.shields.io/badge/GitHub-181717?style=flat&logo=github&logoColor=white" alt="ditto-d on GitHub"></a></td>
    <td align="center"><a href="https://github.com/Darxware"><img src="https://img.shields.io/badge/GitHub-181717?style=flat&logo=github&logoColor=white" alt="Darxware on GitHub"></a></td>
    <td align="center"><a href="https://github.com/isaia1a"><img src="https://img.shields.io/badge/GitHub-181717?style=flat&logo=github&logoColor=white" alt="isaia1a on GitHub"></a></td>
  </tr>
</table>

<!-- MARKDOWN LINKS & IMAGES -->
[contributors-shield]: https://img.shields.io/badge/contributors-4-blue.svg?style=for-the-badge
[contributors-url]: https://github.com/JC989/sse-leakage-project/graphs/contributors
[license-shield]: https://img.shields.io/github/license/JC989/sse-leakage-project.svg?style=for-the-badge
[license-url]: https://github.com/JC989/sse-leakage-project/blob/main/LICENSE
[Python]: https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white
[Python-url]: https://www.python.org/
[NumPy]: https://img.shields.io/badge/NumPy-013243?style=for-the-badge&logo=numpy&logoColor=white
[NumPy-url]: https://numpy.org/
[SciPy]: https://img.shields.io/badge/SciPy-8CAAE6?style=for-the-badge&logo=scipy&logoColor=white
[SciPy-url]: https://scipy.org/
[pandas]: https://img.shields.io/badge/pandas-150458?style=for-the-badge&logo=pandas&logoColor=white
[pandas-url]: https://pandas.pydata.org/
[Matplotlib]: https://img.shields.io/badge/Matplotlib-11557C?style=for-the-badge&logo=python&logoColor=white
[Matplotlib-url]: https://matplotlib.org/
[pytest]: https://img.shields.io/badge/pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white
[pytest-url]: https://pytest.org/
