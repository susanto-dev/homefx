"""Bind an explicit synthetic download reference to one personal source menu."""
import re

from tools.direct_selection import _title
from tools.native_playback import _blocked_owner
from resources.lib.debrid_client import Download
from resources.lib.debrid_session import AuthError, Session
from resources.lib.playback_events import _integer


class CloudReads(Session):
    """Read one memory-backed fixture grant without ever claiming a refresh.

    Reuse the provider client, pagination and operation lock. The normal
    Session._ready may rotate credentials even after a successful preflight.
    Pin both account and downloads, including every page, to the same grant.
    """

    def __init__(self, session, generation, cancelled):
        if type(session) is not Session or not _integer(generation, 1):
            raise ValueError('invalid_cloud_session')

        def deny(*args, **kwargs):
            raise AuthError('cloud_read_only')

        def get(method, path, headers, body):
            if method != 'GET' or body is not None:
                raise AuthError('cloud_read_only')
            return session._api(method, path, headers, body)

        super().__init__(session._store, deny, get, session._client_id, clock=session._clock,
                         refresh_margin=session._margin)
        self._operation_lock = session._operation_lock
        self._original = session
        self._generation = generation
        self._stop = cancelled

    def status(self):
        return self._original.status()

    def _ready(self, expected_generation):
        if expected_generation is not None and expected_generation != self._generation:
            raise AuthError('session_changed')
        return self._current(self._generation)

    def _current(self, generation):
        if generation != self._generation or self._stop() is not False:
            raise AuthError('session_changed')
        snapshot = self._original._resolution_snapshot(generation)
        if self._stop() is not False:
            raise AuthError('session_changed')
        self._original._ready_generation(generation)
        return snapshot


def _lookup(rows, target):
    """Accept complete fixture traversals only, with unique opaque IDs."""
    if type(rows) is not tuple or len(rows) > 2000:
        return None
    seen = set()
    selected = None
    for row in rows:
        if (type(row) is not Download or type(row.id) is not str
                or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', row.id) or row.id in seen
                or type(row.url) is not str or row.url != 'https://cdn.example/private/' + row.id
                or type(row.filename) is not str or not row.filename.strip()
                or len(row.filename) > 1024 or not _integer(row.filesize, 1)):
            return None
        seen.add(row.id)
        if row.id == target:
            selected = row
    return selected


def cloud_choice(identity, generation, reference, *, session, cancelled, confirm):
    """Build the cloud group for choose_source using one offline fixture session.

    The viewer supplies cloud:<id> independently of title metadata. The prompt
    must confirm both identity and rights. Recheck the same download after
    confirmation. Return None on uncertainty or refusal, never a negative
    catalogue result that would trigger external discovery. The caller must
    discard the group on profile changes, even at the same generation.
    """
    title = _title(identity)
    if (title is None or not _integer(generation, 1) or type(reference) is not str
            or not re.fullmatch(r'cloud:[A-Za-z0-9_-]{1,64}', reference)
            or not callable(confirm)):
        return None
    target = reference[6:]
    if type(session) is Session:
        session = CloudReads(session, generation, cancelled)

    # The dialog owns a separate copy. Keep its approval tied to the
    # selected title through the final download readback.
    prompt = title.copy()

    def current():
        return (_blocked_owner(cancelled, session.current_generation, generation) is None
                and _title(identity) == title and _title(prompt) == title)

    try:
        if not current():
            return None
        entry = _lookup(session.downloads(), target)
        if entry is None or not current():
            return None
        # The private download URL and filename stay out of the prompt and menu.
        answer = confirm(prompt, reference, entry.filesize)
        if (type(answer) is not tuple or len(answer) != 2
                or answer[0] is not True or answer[1] is not True or not current()):
            return None
        if _lookup(session.downloads(), target) != entry or not current():
            return None
    except Exception:
        return None
    return (dict(identity=title, generation=generation, fixture=reference, authorized=True),)
