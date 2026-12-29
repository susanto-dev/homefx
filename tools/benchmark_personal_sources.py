"""Compare fabricated source menu waits. No device latency or real provider calls."""
from dataclasses import asdict
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.source_discovery import SourceDiscovery


def _run(*, local=False, local_only=False, unknown=False, alternatives=False):
    now = 0
    menu = SourceDiscovery(7, lambda: False, lambda: 7, clock=lambda: now)

    def reader(milliseconds, fixtures):
        def read(title):
            nonlocal now
            now += milliseconds * 1_000_000
            if fixtures is None:
                raise TimeoutError
            return [dict(identity=title, generation=7, authorized=True, fixture=key) for key in fixtures]
        return read

    def picker(labels, unavailable, can_search):
        nonlocal now
        now += 30_000_000_000  # Rehearse a long decision, never part of discovery.
        return 'search' if alternatives and can_search else -1

    # Exercise the per-group bound, including a full set of external results.
    files = [f'/homefx-rehearsal/item{i}.mkv' for i in range(20)] if local else []
    status, _ = menu.choose(dict(kind='movie', trakt_id=42), local_only=local_only,
                            local=reader(4, files), supplied=reader(6, []),
                            cloud=reader(500 if unknown else 90, None if unknown else []),
                            search=reader(700, [f'cloud:result{i}' for i in range(20)]),
                            reviewed=True, configured=True, enabled=True, picker=picker)
    if status != 'cancelled':
        raise ValueError('unexpected_fixture_result')
    return asdict(menu.timing)


def measure():
    return dict(local_only=_run(local=True, local_only=True), personal=_run(local=True),
                alternatives=_run(local=True, alternatives=True), absent=_run(),
                cloud_timeout=_run(unknown=True), timeout_manual=_run(unknown=True, alternatives=True))


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
