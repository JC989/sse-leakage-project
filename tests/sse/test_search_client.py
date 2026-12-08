from unittest import TestCase

from sseleak.search import SearchClient, lookup


class SearchClientTest(TestCase):
    def test_lookup_decrypts_to_unique_matching_record_ids(self) -> None:
        records = [
            ["diabetes", "diabetes", "appointment"],
            ["appointment", "blood"],
            ["diabetes", "medication"],
        ]
        client = SearchClient()
        index = client.build_index(records)

        for keyword, expected_ids in [
            ("diabetes", [0, 2]),
            ("appointment", [0, 1]),
            ("blood", [1]),
            ("medication", [2]),
            ("asthma", []),
        ]:
            with self.subTest(keyword=keyword):
                encrypted_ids = lookup(index, client.make_token(keyword))
                self.assertEqual(client.decrypt_ids(encrypted_ids), expected_ids)

    def test_padding_changes_counts_without_changing_real_matches(self) -> None:
        records = [
            ["diabetes", "diabetes", "appointment"],
            ["diabetes", "appointment"],
            ["appointment", "blood"],
        ]
        client = SearchClient()
        unpadded = client.build_index(records)
        padded = client.build_index(records, padding_block_size=2)

        for keyword, expected_ids, padded_count in [
            ("diabetes", [0, 1], 2),
            ("appointment", [0, 1, 2], 4),
            ("blood", [2], 2),
            ("asthma", [], 0),
        ]:
            with self.subTest(keyword=keyword):
                token = client.make_token(keyword)
                original_entries = lookup(unpadded, token)
                padded_entries = lookup(padded, token)
                self.assertEqual(len(original_entries), len(expected_ids))
                self.assertEqual(len(padded_entries), padded_count)
                self.assertEqual(client.decrypt_ids(original_entries), expected_ids)
                self.assertEqual(client.decrypt_ids(padded_entries), expected_ids)

    def test_padding_block_size_must_be_positive(self) -> None:
        client = SearchClient()
        for block_size in (0, -2):
            with self.subTest(block_size=block_size):
                with self.assertRaisesRegex(ValueError, "padding_block_size"):
                    client.build_index([], padding_block_size=block_size)
