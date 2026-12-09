from sseleak.main import observe_queries, reference_with_overlap
from sseleak.search import SearchClient


def test_byte_metrics_count_all_index_entries_and_each_query_response():
    client = SearchClient()
    queries = ["queried", "missing", "queried"]
    records = [["queried", "unqueried"], ["unqueried"]]
    unpadded = observe_queries(client, client.build_index(records), queries)
    padded = observe_queries(client, client.build_index(records, padding_block_size=2), queries)

    assert unpadded.observed == {0: 1, 1: 0}
    assert padded.observed == {0: 2, 1: 0}
    assert unpadded.storage_bytes == 2 * 32 + 3 * 32
    assert padded.storage_bytes == 2 * 32 + 4 * 32
    assert unpadded.bandwidth_bytes == 2 * 32
    assert padded.bandwidth_bytes == 4 * 32


def test_reference_overlap_replaces_the_requested_fraction_of_private_records():
    private = [[str(index)] for index in range(4)]
    reference = [["reference"]] * 5

    assert reference_with_overlap(private, reference, 0.0) == reference
    half = reference_with_overlap(private, reference, 0.5)
    full = reference_with_overlap(private, reference, 1.0)

    assert len(half) == len(full) == len(reference)
    assert sum(record in private for record in half) == 2
    assert sum(record in private for record in full) == 4
    assert all(full[index] == record for index, record in enumerate(half) if record in private)
    assert reference == [["reference"]] * 5
