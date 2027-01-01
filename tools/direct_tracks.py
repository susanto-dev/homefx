"""Manual embedded track selection for a single direct recording."""
from threading import Lock

from tools.native_tracks import pick_track


class EmbeddedTracks:
    """The recorder supplies stream access and a guard bound to this attempt.

    No search or download interface is provided for provider-backed media.
    """

    def __init__(self, player, active):
        self._player, self._active = player, active
        self._lock = Lock()

    @property
    def busy(self):
        return self._lock.locked()

    def select_subtitle(self, picker, *, requested, preferred=None, compact=False, language=None):
        if requested is not True:
            return 'ignored'
        if not self._lock.acquire(blocking=False):
            return 'busy'
        try:
            return pick_track(self._player, picker, self._active, preferred, compact=compact, language=language)
        finally:
            self._lock.release()
