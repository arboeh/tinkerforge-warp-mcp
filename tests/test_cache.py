import threading

from tinkerforge_warp_mcp.cache import StateCache


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def test_get_returns_none_for_unknown_topic() -> None:
    assert StateCache().get("evse/state") is None


def test_set_and_get_roundtrip_with_timestamp() -> None:
    clock = Clock()
    cache = StateCache(clock)

    cache.set("evse/state", b"{}")
    entry = cache.get("evse/state")

    assert entry is not None
    assert entry.payload == b"{}"
    assert entry.received_at == 100.0


def test_age_grows_with_the_clock() -> None:
    clock = Clock()
    cache = StateCache(clock)
    cache.set("evse/state", b"{}")
    entry = cache.get("evse/state")
    assert entry is not None

    clock.now = 112.5

    assert cache.age_s(entry) == 12.5


def test_newer_payload_replaces_older_one() -> None:
    cache = StateCache()
    cache.set("a", b"1")
    cache.set("a", b"2")

    entry = cache.get("a")

    assert entry is not None
    assert entry.payload == b"2"
    assert len(cache) == 1


def test_entries_are_independent_copies() -> None:
    cache = StateCache()
    source = bytearray(b"abc")

    cache.set("a", source)
    source[0] = ord("x")

    entry = cache.get("a")
    assert entry is not None
    assert entry.payload == b"abc"


def test_topics_are_listed_sorted() -> None:
    cache = StateCache()
    cache.set("b", b"1")
    cache.set("a", b"1")

    assert cache.topics() == ("a", "b")


def test_concurrent_writers_do_not_lose_entries() -> None:
    cache = StateCache()

    def write(offset: int) -> None:
        for index in range(200):
            cache.set(f"t/{offset}/{index}", b"x")

    threads = [threading.Thread(target=write, args=(n,)) for n in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(cache) == 800
