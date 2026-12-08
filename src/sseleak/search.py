"""Encrypted keyword lookup for the generated private records.

    client = SearchClient()
    index = client.build_index(private_records, padding_block_size=8)
    token = client.make_token(keyword)
    encrypted_ids = lookup(index, token)
    record_ids = client.decrypt_ids(encrypted_ids)
"""

from collections.abc import Iterable
from random import SystemRandom
from secrets import token_bytes

from cryptography.fernet import Fernet

from .crypto import make_token as make_hmac_token

EncryptedIndex = dict[bytes, list[bytes]]
_DUMMY_PREFIX = b"d"


def _pad_postings(record_ids: list[bytes], block_size: int) -> list[bytes]:
    dummy_count = -len(record_ids) % block_size
    padded_count = len(record_ids) + dummy_count
    dummy_positions = set(SystemRandom().sample(range(padded_count), dummy_count))

    # Use equal-length plaintexts so ciphertext size cannot identify dummy IDs.
    width = len(record_ids[-1])
    dummy = _DUMMY_PREFIX * width
    real_ids = iter(record_ids)
    return [
        dummy if position in dummy_positions else next(real_ids).zfill(width)
        for position in range(padded_count)
    ]


class SearchClient:
    """Own the search key and the Fernet key for an encrypted index."""

    def __init__(self) -> None:
        self._search_key = token_bytes(32)
        self._fernet = Fernet(Fernet.generate_key())

    def make_token(self, keyword: str) -> bytes:
        """Create a search token after trimming whitespace and folding case."""
        return make_hmac_token(self._search_key, keyword.strip().casefold())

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
            record_tokens = {self.make_token(word) for word in record}
            encoded_id = str(record_id).encode("ascii")
            for token in record_tokens:
                postings.setdefault(token, []).append(encoded_id)

        index: EncryptedIndex = {}
        for token, entries in postings.items():
            if padding_block_size is not None:
                entries = _pad_postings(entries, padding_block_size)
            index[token] = [self._fernet.encrypt(entry) for entry in entries]
        return index

    def decrypt_ids(self, encrypted_ids: Iterable[bytes]) -> list[int]:
        """Authenticate results and return only real IDs in lookup order."""
        record_ids = []
        for entry in encrypted_ids:
            plaintext = self._fernet.decrypt(entry)
            if not plaintext.startswith(_DUMMY_PREFIX):
                record_ids.append(int(plaintext))
        return record_ids


def lookup(index: EncryptedIndex, token: bytes) -> list[bytes]:
    """Return the encrypted postings for a token using only server-side data."""
    return index.get(token, []).copy()
