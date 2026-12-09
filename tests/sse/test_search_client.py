from unittest import TestCase

from cryptography.exceptions import InvalidTag

from sseleak.crypto import NONCE_SIZE, decrypt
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
                token = client.make_token(keyword)
                encrypted_ids = lookup(index, token)
                self.assertEqual(client.decrypt_ids(encrypted_ids, token), expected_ids)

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
                self.assertEqual(client.decrypt_ids(original_entries, token), expected_ids)
                self.assertEqual(client.decrypt_ids(padded_entries, token), expected_ids)

    def test_swapping_postings_between_tokens_fails_authentication(self) -> None:
        client = SearchClient()
        index = client.build_index([["blood", "medication"]])
        blood = client.make_token("blood")
        medication = client.make_token("medication")
        index[blood], index[medication] = index[medication], index[blood]

        for token in (blood, medication):
            with self.assertRaises(InvalidTag):
                client.decrypt_ids(lookup(index, token), token)

    def test_all_postings_encode_four_byte_ids_or_dummy_markers(self) -> None:
        client = SearchClient()
        records = [["small"]] + [[] for _ in range(255)] + [["large"]]
        for padding in (None, 3):
            index = client.build_index(records, padding_block_size=padding)
            for keyword, record_id in (("small", 0), ("large", 256)):
                with self.subTest(padding=padding, keyword=keyword):
                    token = client.make_token(keyword)
                    entries = lookup(index, token)
                    self.assertEqual({len(entry) for entry in entries}, {NONCE_SIZE + 4 + 16})
                    plaintexts = [decrypt(client._encryption_key, entry, token) for entry in entries]
                    expected = [record_id.to_bytes(4, "big")]
                    if padding:
                        expected.extend([b"\xff\xff\xff\xff"] * (padding - 1))
                    self.assertCountEqual(plaintexts, expected)
                    self.assertEqual(client.decrypt_ids(entries, token), [record_id])

    def test_padding_block_size_must_be_positive(self) -> None:
        client = SearchClient()
        for block_size in (0, -2):
            with self.subTest(block_size=block_size):
                with self.assertRaisesRegex(ValueError, "padding_block_size"):
                    client.build_index([], padding_block_size=block_size)
