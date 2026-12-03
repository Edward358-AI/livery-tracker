"""Power-cut resilience: a zeroed state file must never brick startup.

A hard shutdown can persist a rename without its data, leaving a correctly
sized file of NUL bytes (flights_today.json, 2026-10-10). Startup quarantines
it and runs; the config additionally keeps a .bak to fall back on.
"""

import json

from livery_tracker.config import Config, config_file, data_dir, flights_file
from livery_tracker.flights import EventState, EventType, FlightEvent, FlightStore


def zeroed(path, size=4096):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x00" * size)


def test_corrupt_flights_file_is_quarantined_not_fatal():
    zeroed(flights_file())

    store = FlightStore()   # used to raise JSONDecodeError and crash-loop

    assert store.events == {}
    assert not flights_file().exists(), "the corrupt file is moved aside"
    strays = list(data_dir().glob("flights_today.json.corrupt-*"))
    assert len(strays) == 1, "quarantined with a timestamp for forensics"


def test_store_still_works_after_quarantine():
    zeroed(flights_file())
    store = FlightStore()
    from datetime import datetime, timezone
    store.upsert(FlightEvent(
        id="x", tail="N265AK", livery="", type=EventType.ARRIVAL,
        target_airport="SFO", scheduled_time=datetime.now(timezone.utc),
        route_origin="SEA", route_destination="SFO",
        status=EventState.WAITING_2H,
    ))
    assert FlightStore().events.keys() == {"x"}   # persists normally again


def test_corrupt_config_falls_back_to_the_backup():
    config = Config()
    config.watchlist = {"N265AK": {"airline": "Alaska Airlines"}}
    config.save()                                  # writes main + .bak
    zeroed(config_file())                          # power cut eats the main copy

    restored = Config.load()
    assert restored.watchlist == {"N265AK": {"airline": "Alaska Airlines"}}


def test_corrupt_config_without_backup_starts_empty_not_dead():
    zeroed(config_file())
    assert Config.load().watchlist == {}


def test_save_keeps_two_copies():
    config = Config()
    config.watchlist = {"N265AK": {}}
    config.save()
    bak = config_file().with_name(config_file().name + ".bak")
    assert json.loads(bak.read_text(encoding="utf-8"))["watchlist"] == {"N265AK": {}}
