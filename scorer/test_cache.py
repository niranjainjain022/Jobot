import cache


def test_same_input_produces_same_hash():
    h1 = cache.make_hash("resume text", "job description")
    h2 = cache.make_hash("resume text", "job description")
    assert h1 == h2


def test_different_input_produces_different_hash():
    h1 = cache.make_hash("resume A", "job description")
    h2 = cache.make_hash("resume B", "job description")
    assert h1 != h2


def test_cache_miss_returns_none(tmp_path):
    db_path = tmp_path / "cache.db"
    h = cache.make_hash("resume", "job")
    assert cache.get_cached(h, db_path=db_path) is None


def test_cache_hit_after_set(tmp_path):
    db_path = tmp_path / "cache.db"
    h = cache.make_hash("resume", "job")
    result = {"score": 85, "reason": "Strong match"}

    cache.set_cached(h, result, db_path=db_path)

    assert cache.get_cached(h, db_path=db_path) == result


def test_set_cached_overwrites_existing_entry(tmp_path):
    db_path = tmp_path / "cache.db"
    h = cache.make_hash("resume", "job")

    cache.set_cached(h, {"score": 10, "reason": "first"}, db_path=db_path)
    cache.set_cached(h, {"score": 90, "reason": "second"}, db_path=db_path)

    assert cache.get_cached(h, db_path=db_path) == {"score": 90, "reason": "second"}
