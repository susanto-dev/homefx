"""Bind an explicit synthetic download reference to one personal source menu."""
import re

from tools.direct_selection import _title
from tools.native_playback import _blocked_owner
from resources.lib.debrid_client import Download
from resources.lib.playback_events import _integer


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

    def current():
        return (_blocked_owner(cancelled, session.current_generation, generation) is None
                and _title(identity) == title)

    try:
        if not current():
            return None
        entry = _lookup(session.downloads(), target)
        if entry is None or not current():
            return None
        # The private download URL and filename stay out of the prompt and menu.
        answer = confirm(title.copy(), reference, entry.filesize)
        if (type(answer) is not tuple or len(answer) != 2
                or answer[0] is not True or answer[1] is not True or not current()):
            return None
        if _lookup(session.downloads(), target) != entry or not current():
            return None
    except Exception:
        return None
    return (dict(identity=title, generation=generation, fixture=reference, authorized=True),)
