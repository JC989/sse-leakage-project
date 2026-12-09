from sseleak.attack import guess_keywords, match_keywords


def test_padding_aware_guesses_use_nonempty_bucket_midpoint():
    reference = [["upper", "middle"]] * 5 + [["upper"]] + [[]] * 4
    candidates = ["upper", "middle", "absent"]
    observed = {"padded": 6, "empty": 0}

    unadjusted, _ = guess_keywords(observed, 10, reference, candidates, seed=0)
    adjusted, ties = guess_keywords(
        observed, 10, reference, candidates, seed=0, padding_block_size=2
    )

    assert unadjusted == {"padded": "upper", "empty": "absent"}
    assert adjusted == {"padded": "middle", "empty": "absent"}
    assert ties == 0
    assert match_keywords(observed, 10, reference, candidates, padding_block_size=2) == adjusted


def test_hungarian_matching_minimizes_total_distance_with_unique_keywords():
    reference = [["common"]] * 5 + [[]] * 5
    candidates = ["absent", "common"]
    observed = {"lower": 4, "higher": 5}

    independent, _ = guess_keywords(observed, 10, reference, candidates, seed=0)
    assert independent == {"lower": "common", "higher": "common"}
    assert match_keywords(observed, 10, reference, candidates) == {
        "lower": "absent",
        "higher": "common",
    }


def test_hungarian_matching_leaves_excess_tokens_unassigned():
    result = match_keywords({"lower": 1, "higher": 2}, 2, [["common"]], ["common"])
    assert result == {"higher": "common"}
