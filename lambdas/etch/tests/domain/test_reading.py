from etch.domain.reading import Reading, Summary, summarize


def test_summarize():
    readings = [
        Reading(ts_ms=1, temperature=20, humidity=55),
        Reading(ts_ms=2, temperature=22, humidity=58),
        Reading(ts_ms=3, temperature=21, humidity=61),
    ]
    assert summarize(readings) == Summary(current=21, minimum=20, maximum=22, mean=21, humidity=61, ts_ms=3)


def test_summarize_ignores_readings_without_temperature():
    readings = [Reading(ts_ms=1, temperature=20), Reading(ts_ms=2, humidity=50)]
    assert summarize(readings) == Summary(current=20, minimum=20, maximum=20, mean=20, humidity=50, ts_ms=2)


def test_summarize_without_any_temperature():
    assert summarize([Reading(ts_ms=1, humidity=50)]) is None
    assert summarize([]) is None
