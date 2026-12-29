"""One offline Home personal source rehearsal per synthetic profile."""
from threading import Lock
from time import monotonic_ns

from tools.direct_selection import _title
from tools.skin_readers import SourceGrants
from tools.skin_details import CardDetails
from tools.skin_episodes import EpisodeChoice
from tools.skin_home import HomeRows
from tools.skin_playlists import PlaylistError
from tools.source_discovery import SourceDiscovery


class _Recorder:
    """Only fabricated paths reach this sink. No player or file access."""

    def __init__(self):
        self.items = []
        self.confirm = None

    def play(self, *, item):
        # One last series check after the native generation probes. An
        # interrupted call is uncertain and must not be replayed.
        if self.confirm is None or not self.confirm():
            raise PlaylistError('selection_lost')
        self.items.append(item)

    def getPlayingFile(self):
        return self.items[-1] if self.items else ''


class SkinSource:
    """Share the same handoff across selections. Retain the callback at dispatch."""

    def __init__(self, rows, cancelled, *, clock=monotonic_ns):
        if type(rows) is not HomeRows or not callable(cancelled):
            raise PlaylistError('invalid_source')
        self._rows = rows
        self._cancelled = cancelled
        self._scope = rows._snapshot()._scope
        self._lock = Lock()
        self._return = None
        self._recorder = _Recorder()
        self._media = _Recorder()
        self._check = None
        self._menu = SourceDiscovery(self._scope[1], self._stopped, self._generation, clock=clock,
                                     local_player=self._recorder, media_player=self._media,
                                     resume_account=self._scope[0])

    @property
    def timing(self):
        return self._menu.timing

    @property
    def media_recorded(self):
        return tuple(self._media.items)

    @property
    def media_callbacks(self):
        return self._menu.media_callbacks

    def __reduce__(self):
        raise TypeError('noncopyable_source')

    @property
    def recorded(self):
        return tuple(self._recorder.items)

    @property
    def local_callbacks(self):
        return self._menu.local_callbacks

    def active(self, callbacks):
        """Revalidate one dispatched card for a synchronous player control.

        Native controls additionally check the playing file and their own
        attempt state. A queued terminal event already closes the UI.
        """
        binding = self._return
        if (callbacks is None or binding is None or callbacks is not binding[0]
                or callbacks is not self.local_callbacks or callbacks.terminal_captured):
            return False
        try:
            if self._cancelled() is not False:
                return False
            current = self._menu._local.current
            if current.snapshot().state not in ('playing', 'paused'):
                return False
            binding[1].card(self._rows)
            return (binding is self._return and callbacks is self.local_callbacks
                    and not callbacks.terminal_captured)
        except Exception:
            return False

    def _generation(self):
        if self._rows._read(lambda source: source.belongs_to(*self._scope)):
            return self._scope[1]
        return None

    def _stopped(self):
        if self._cancelled() is not False:
            return True
        return self._check is not None and not self._check()

    def _identity(self, selection, identity):
        kind, key, _ = selection.card(self._rows)
        if kind == 'movie':
            title = _title(identity)
            if title == {'kind': 'movie', 'trakt_id': key}:
                return title
        elif kind == 'show' and type(identity) is EpisodeChoice:
            title = _title(identity.identity(self._rows, selection))
            if title and title.get('show_trakt_id') == key:
                return title
        return None

    def choose(self, selection, identity, *, requested, local, picker):
        """Require an explicit action and one exact local choice. Never search elsewhere.

        For movies supply a movie identity. For shows supply the original
        EpisodeChoice. Local entries are the fabricated SourceHandoff fixtures.
        """
        def local_picker(labels, unknown, can_search):
            if not labels:
                # A rejected local fixture has no selectable rows.
                raise PlaylistError('unavailable')
            return picker(labels, unknown, can_search)

        return self.discover(selection, identity, requested=requested, local=lambda _: local,
                             supplied=None, cloud=None, picker=local_picker if callable(picker) else None,
                             scope='local')

    def discover(self, selection, identity, *, requested, local, supplied, cloud, picker, scope=None):
        """Read the selected scope or all personal groups. Never initiate external search.

        Only fabricated local paths and already playable media.example links
        have recording sinks. Other choices cannot start a different route.
        """
        if requested is not True:
            return 'ignored'
        if type(selection) is not CardDetails or not callable(picker):
            return 'invalid'
        if not self._lock.acquire(blocking=False):
            return 'busy'
        try:
            if self._cancelled() is not False:
                return 'cancelled'
            title = self._identity(selection, identity)
            if title is None:
                return 'invalid'
            grants = SourceGrants(title, self._scope[1])

            def granted():
                # No callback after the final cancellation probe.
                return (self._rows.revision is selection._revision
                        and self._rows._snapshot()._retains(selection._row_id)
                        and (type(identity) is EpisodeChoice or _title(identity) == title)
                        and grants.current())

            def current():
                # Frequent native polls need not reload a full episode list.
                selection.card(self._rows)
                return granted()

            def confirmed():
                # The series reader can process cancellation while rebuilding
                # its snapshot. Recheck the card and grant after it returns.
                return (not self._stopped() and self._identity(selection, identity) == title
                        and current() and self._cancelled() is False and granted())

            def pick(*args):
                if not confirmed():
                    return -1
                answer = picker(*args)
                if type(answer) is int and answer >= 0 and not confirmed():
                    return -1
                return answer

            self._check = current
            self._recorder.confirm = confirmed
            self._media.confirm = confirmed
            previous = self.media_callbacks
            status, _ = self._menu.choose(
                title, scope=scope, local=grants.wrap('local', local),
                supplied=grants.wrap('supplied', supplied), cloud=grants.wrap('cloud', cloud), picker=pick)
            if status == 'accepted':
                handle = self.media_callbacks if self.media_callbacks is not previous else self.local_callbacks
                self._return = handle, selection
            return status
        except Exception:
            # Fixture failures cannot leak private labels or paths.
            return 'unavailable'
        finally:
            self._recorder.confirm = self._media.confirm = None
            self._check = None
            self._lock.release()

    def take_focus(self, callbacks):
        """Consume one return after delivery, never merely on capture of a stop."""
        if callbacks is None or not self._lock.acquire(blocking=False):
            return None
        try:
            if (self._return is None or callbacks is not self._return[0]
                    or (callbacks is not self.local_callbacks and callbacks is not self.media_callbacks)
                    or not callbacks.terminal_accepted):
                return None
            _, selected = self._return
            self._return = None
            if self._cancelled() is False:
                return selected.return_focus(self._rows)
        except Exception:
            # The profile or visible row may have gone away during playback.
            return None
        finally:
            self._lock.release()
        return None
