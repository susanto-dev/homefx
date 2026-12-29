"""Explicit Video saves and offline choices from fabricated bytes only."""
from tools.direct_selection import _title
from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin
from tools.offline_download import DownloadStore
from tools.widget_source import WidgetSource
from tools.widget_target import WidgetTarget


class WidgetDownloads:
    """One private synthetic profile. Never reopen a library or consult a service.

    authorized(title, episode_id, rights_key) is a pure local check for
    offline use. Keep the same opaque rights key through storage and reopen.
    """

    def __init__(self, source, store, *, authorized):
        if (type(source) is not WidgetSource or type(store) is not DownloadStore
                or not callable(authorized) or not source._owned()
                or not store.bind(source._account, source._generation)):
            raise ValueError('invalid_offline_profile')
        self._scope = source._account, source._generation
        self._source, self._store, self._authorized = source, store, authorized
        self._rows = ()

    def _owned(self):
        source = self._source
        return (source._owned() and self._store._active()
                and type(source._account) is str and type(source._generation) is int
                and (source._account, source._generation) == self._scope)

    def save(self, origin, *, requested, rights_key, size, digest, chunks, confirm):
        """Confirm this exact movie or episode before reading synthetic chunks."""
        if requested is not True:
            return 'ignored'
        if (type(origin) not in (ListOrigin, EpisodeOrigin) or type(rights_key) is not object
                or type(size) is not int or size <= 0 or not callable(confirm)):
            return 'invalid'
        if not self._source._lock.acquire(blocking=False):
            return 'busy'
        try:
            if not self._owned():
                return 'unavailable'
            target = WidgetTarget(self._source, origin)
            title = origin.identity
            episode = target.trakt_id if target.kind == 'episode' else None

            def allowed():
                return (target.current() == self._scope and self._owned()
                        and self._authorized(title.copy(), episode, rights_key) is True)

            if not allowed():
                return 'unavailable'
            if confirm(title.copy(), size) is not True:
                return 'cancelled'
            if not allowed():
                return 'unavailable'
            return self._store.save(title, episode_id=episode, size=size, digest=digest, chunks=chunks,
                                    rights_key=rights_key, offline_grant=allowed,
                                    cancelled=lambda: not self._owned())
        except Exception:
            return 'unavailable'
        finally:
            self._source._lock.release()

    def titles(self, *, manage=False):
        """Refresh detached rows. Management includes revoked copies for removal only."""
        if type(manage) is not bool or not self._source._lock.acquire(blocking=False):
            return None
        try:
            self._rows = ()
            entries = []

            def visible(title, episode, key):
                if self._owned() and (manage or self._authorized(title.copy(), episode, key) is True):
                    entries.append((title.copy(), episode, key))
                    return True
                return False

            titles = self._store.titles(offline_grant=visible) if self._owned() else None
            if titles is None or len(titles) != len(entries):
                return None
            rows = []
            for row, (title, episode, key) in zip(titles, entries):
                version = self._store.version(title, episode_id=episode, rights_key=key)
                if version is None or row != title:
                    return None
                rows.append((row, title, episode, key, version, manage))
            if not self._owned():
                return None
            self._rows = tuple(rows)
            return titles
        except Exception:
            return None
        finally:
            self._source._lock.release()

    def choose(self, row, *, requested, picker):
        """Require a second explicit choice. No automatic source or fallback."""
        return self._action(row, requested, picker, remove=False)

    def remove(self, row, *, requested, confirm):
        """Remove only the selected version after separate viewer consent."""
        return self._action(row, requested, confirm, remove=True)

    def _action(self, row, requested, dialog, *, remove):
        if requested is not True:
            return 'ignored'
        source = self._source
        if not source._lock.acquire(blocking=False):
            return 'busy'
        try:
            if any(handle is not None and not handle.terminal_accepted for handle in
                   (source.local_callbacks, source.media_callbacks, source.cloud_callbacks, source.host_callbacks)):
                return 'busy'
            entry = next((item for item in self._rows if item[0] is row), None)
            if entry is None or not callable(dialog):
                return 'unavailable'
            _, title, episode, key, version, manage = entry

            def current():
                return self._owned() and _title(row) == title

            def unchanged():
                return current() and self._store.version(title, episode_id=episode, rights_key=key) == version

            if (manage and not remove) or not unchanged():
                return 'unavailable'
            if remove:
                if dialog(title.copy()) is not True:
                    return 'cancelled'
                if not current():
                    return 'unavailable'
                return self._store.remove(title, requested=True, episode_id=episode,
                                          rights_key=key, expected_fixture=version)

            def allowed():
                return current() and self._authorized(title.copy(), episode, key) is True

            def verified():
                selection, handle = source._menu._local.current, source.local_callbacks
                return (allowed() and self._store.fixture(title, episode_id=episode, rights_key=key,
                                                         offline_grant=allowed) == version
                        and selection.snapshot().state == 'waiting' and unchanged() and allowed()
                        and selection is source._menu._local.current and handle is source.local_callbacks
                        and selection._selected._still_observed('waiting') and not handle.terminal_captured)

            def pick(*args):
                if not unchanged() or not allowed():
                    return -1
                choice = dialog(*args)
                return choice if unchanged() and allowed() else -1

            source._return = source._pending_host = source._menu._pending = None
            if not allowed():
                return 'unavailable'
            source._local.confirm = verified
            candidate = dict(identity=title, generation=self._scope[1], authorized=True, fixture=version)
            status, _ = source._menu.choose(title, local=lambda _: [candidate], scope='local',
                                            supplied=None, cloud=None, picker=pick)
            return status
        except Exception:
            return 'unavailable'
        finally:
            source._local.confirm = None
            source._lock.release()
