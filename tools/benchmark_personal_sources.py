"""Compare fabricated source menu waits. No device latency or real provider calls."""
from dataclasses import asdict
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.source_discovery import SourceDiscovery


def _run(*, match=None, scope=None, unknown=False, alternatives=False, refresh=False):
    now = 0
    local_rows = []
    menu = SourceDiscovery(7, lambda: False, lambda: 7, clock=lambda: now)

    def reader(milliseconds, fixtures):
        def read(title):
            nonlocal now
            now += milliseconds * 1_000_000
            if fixtures is None:
                raise TimeoutError
            if refresh and fixtures is files:
                return local_rows
            if refresh and fixtures is downloads:
                local_rows.append(dict(identity=title, generation=7, authorized=True,
                                       fixture='/homefx-rehearsal/new.mkv'))
            return [dict(identity=title, generation=7, authorized=True, fixture=key) for key in fixtures]
        return read

    def picker(labels, unavailable, can_search):
        nonlocal now
        now += 30_000_000_000  # Rehearse a long decision, never part of discovery.
        return 'search' if alternatives and can_search else -1

    # Exercise the per-group bound, including a full set of external results.
    files = [f'/homefx-rehearsal/item{i}.mkv' for i in range(20)] if match == 'local' else []
    links = ['https://media.example/item.mp4'] if match == 'supplied' else []
    downloads = ['cloud:42'] if match == 'cloud' else []
    status, _ = menu.choose(dict(kind='movie', trakt_id=42), scope=scope,
                            local=reader(4, files), supplied=reader(6, links),
                            cloud=reader(500 if unknown else 90, None if unknown else downloads),
                            search=reader(700, [f'cloud:result{i}' for i in range(20)]),
                            reviewed=True, configured=True, enabled=True, picker=picker)
    if status != 'cancelled':
        raise ValueError('unexpected_fixture_result')
    return asdict(menu.timing)


def measure():
    return dict(local_only=_run(match='local', scope='local'), personal=_run(match='local'),
                supplied_only=_run(match='supplied', scope='supplied'), supplied_full=_run(match='supplied'),
                cloud_only=_run(match='cloud', scope='cloud'), cloud_full=_run(match='cloud'),
                alternatives=_run(match='local', alternatives=True), absent=_run(),
                refreshed=_run(refresh=True), refreshed_manual=_run(refresh=True, alternatives=True),
                cloud_timeout=_run(unknown=True), timeout_manual=_run(unknown=True, alternatives=True))


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
