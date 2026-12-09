"""Encrypted keyword lookup for the generated private records.

    client = SearchClient()
    index = client.build_index(private_records, padding_block_size=8)
    token = client.make_token(keyword)
    encrypted_ids = lookup(index, token)
    record_ids = client.decrypt_ids(encrypted_ids, token)
"""

from collections.abc import Iterable
from random import SystemRandom

from . import crypto

EncryptedIndex = dict[bytes, list[bytes]]
_DUMMY_ID = b"\xff\xff\xff\xff"


def _pad_postings(record_ids: list[bytes], block_size: int) -> list[bytes]:
    dummy_count = -len(record_ids) % block_size
    padded_count = len(record_ids) + dummy_count
    dummy_positions = set(SystemRandom().sample(range(padded_count), dummy_count))

    real_ids = iter(record_ids)
    return [
        _DUMMY_ID if position in dummy_positions else next(real_ids)
        for position in range(padded_count)
    ]


class SearchClient:
    """Own the token and AES-GCM encryption keys for an encrypted index."""

    def __init__(self) -> None:
        keys = crypto.derive_keys(crypto.generate_master_key())
        self._token_key = keys.token_key
        self._encryption_key = keys.encryption_key

    def make_token(self, keyword: str) -> bytes:
        """Create a search token after trimming whitespace and folding case."""
        return crypto.make_token(self._token_key, keyword.strip().casefold())

    def build_index(
        self,
        private_records: Iterable[Iterable[str]],
        *,
        padding_block_size: int | None = None,
    ) -> EncryptedIndex:
        """Encrypt zero-based record IDs and optionally pad each nonempty list.

        A positive block size rounds each list up to a multiple of that size.
        Missing keywords have no list. The default leaves the index unpadded.
        """
        if padding_block_size is not None and padding_block_size < 1:
            raise ValueError("padding_block_size must be positive")

        postings: dict[bytes, list[bytes]] = {}
        for record_id, record in enumerate(private_records):
            encoded_id = record_id.to_bytes(4, "big")
            if encoded_id == _DUMMY_ID:
                raise ValueError("record ID is reserved for padding")
            record_tokens = {self.make_token(word) for word in record}
            for token in record_tokens:
                postings.setdefault(token, []).append(encoded_id)

        index: EncryptedIndex = {}
        for token, entries in postings.items():
            if padding_block_size is not None:
                entries = _pad_postings(entries, padding_block_size)
            index[token] = [
                crypto.encrypt(self._encryption_key, entry, associated_data=token)
                for entry in entries
            ]
        return index

    def decrypt_ids(self, encrypted_ids: Iterable[bytes], token: bytes) -> list[int]:
        """Authenticate results and return only real IDs in lookup order."""
        record_ids = []
        for entry in encrypted_ids:
            plaintext = crypto.decrypt(self._encryption_key, entry, associated_data=token)
            if plaintext != _DUMMY_ID:
                record_ids.append(int.from_bytes(plaintext, "big"))
        return record_ids


def lookup(index: EncryptedIndex, token: bytes) -> list[bytes]:
    """Return the encrypted postings for a token using only server-side data."""
    return index.get(token, []).copy()
