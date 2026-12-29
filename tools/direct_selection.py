"""One explicit source decision for an offline Real-Debrid rehearsal."""
import re
import sys
from pathlib import Path
from threading import Lock

_ADDON = str(Path(__file__).resolve().parents[1] / 'addons/plugin.video.homefx')
if _ADDON not in sys.path:
    sys.path.insert(0, _ADDON)
from resources.lib.playback import _metadata
from resources.lib.playback_events import _integer


def _title(identity):
    if type(identity) is not dict:
        return None
    snapshot = identity.copy()
    if (any(type(key) is not str for key in snapshot)
            or type(snapshot.get('kind')) is not str):
        return None
    try:
        return _metadata(snapshot)
    except ValueError:
        return None


def _fixture_link(link):
    return type(link) is str and bool(re.fullmatch(r'https://host\.example/[A-Za-z0-9_-]{1,64}', link))


def selection_title(identity, link):
    """Snapshot the intended title and reject non-fixtures before account preparation."""
    if not _fixture_link(link):
        return None
    return _title(identity)


class DirectSelection:
    """Bind one fabricated link to the exact title and account generation.

    Confirmation flags are supplied by the rehearsal. They cannot establish
    real rights or host support. A refusal, repeated decision or premature
    consumption discards the link. The caller must still guard resolution.
    """

    def __init__(self, identity, link, generation, *, _owner=None):
        self._title = selection_title(identity, link)
        if self._title is None or not _integer(generation, 1):
            raise ValueError('invalid_selection')
        self._generation = generation
        # Only standalone fixtures lack a recording session. A generation
        # number alone cannot distinguish two profiles.
        self._owner = _owner
        self._link = link
        self._confirmed = False
        self._lock = Lock()

    def __reduce__(self):
        # Copy and pickle share this protocol. A shallow copy would share
        # the lock but retain a second, independently spendable link.
        raise TypeError('noncopyable_selection')

    def confirm(self, *, title_matches, authorized, host_supported):
        with self._lock:
            if (self._link is None or self._confirmed or title_matches is not True
                    or authorized is not True or host_supported is not True):
                self._link = None
                return None
            self._confirmed = True
            return self

    def consume(self, identity, generation, *, _owner=None):
        with self._lock:
            link, self._link = self._link, None
            if self._owner is not None and self._owner is not _owner:
                return None
            if (self._confirmed and _integer(generation, 1) and generation == self._generation
                    and _title(identity) == self._title):
                return link
            return None
