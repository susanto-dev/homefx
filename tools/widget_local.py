"""Rehearse a saved Video row through tagged local recording and one fresh return."""
from time import monotonic_ns

from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin
from tools.native_origin import ContinueOrigin
from tools.native_playback import _blocked_owner
from tools.source_discovery import SourceDiscovery
from tools.source_handoff import LocalFixture


def _current(origin, owned):
    # Continue's guard has no final_check argument. Owner probes must be
    # pure flag reads, including when the view check itself changes profile.
    if type(origin) is ContinueOrigin:
        return origin.valid() and owned()
    return origin.valid(final_check=owned)


def _arguments(origin):
    if type(origin) is EpisodeOrigin:
        return origin._source
    if type(origin) is ListOrigin and origin._page is not None:
        return origin._source, origin._page
    return (origin._source,)


class WidgetLocal:
    """One offline profile and recording fixture. No provider or external readers.

    Supply a trusted origin paired with its exact library result. Keep the
    opaque tag passed to record(item, tag) for capture, sample and take_focus.
    A file match alone cannot identify the emitter. No Kodi calls are made.
    """

    def __init__(self, generation, cancelled, current_generation, *, local_fixture, clock=monotonic_ns):
        if type(local_fixture) is not LocalFixture or not all(map(callable, (cancelled, current_generation, clock))):
            raise ValueError('invalid_widget_fixture')
        self._menu = SourceDiscovery(generation, cancelled, current_generation,
                                     local_fixture=local_fixture, clock=clock)
        self.capture = self._menu.local_adapter.capture
        self.sample = self._menu.local_adapter.sample

        def owned():
            return _blocked_owner(cancelled, current_generation, generation) is None

        self._owned = owned

    def __reduce__(self):
        raise TypeError('noncopyable_widget_local')

    @property
    def timing(self):
        return self._menu.timing

    def discover(self, origin, *, requested, local, picker):
        """Only an explicit request can share the selected title with a fixture reader."""
        if requested is not True:
            return 'ignored'
        if (type(origin) not in (ListOrigin, EpisodeOrigin, ContinueOrigin)
                or not callable(local) or not callable(picker)):
            return 'invalid'
        status, _ = self._menu.choose(origin.identity, local=local, supplied=None, cloud=None,
                                      scope='local', picker=picker, local_origin=origin,
                                      view_current=lambda: _current(origin, self._owned))
        return status

    def take_focus(self, read, *, origins=()):
        """Read the original route once, returning a zero-based index or None.

        Pass the corresponding synthetic library method (widget_list,
        widget_list_page, widget_episodes or widget_continue). A failed read
        spends the return. A queued, foreign or ambiguous stop does not.
        """
        tagged = self._menu.local_adapter
        # Share the discovery reservation across the read and lookup. A
        # callback can still arrive, but another menu cannot take this slot.
        return tagged._run(None, None, self._refresh, tagged._adapter, read, origins)

    @staticmethod
    def _refresh(adapter, read, origins):
        dispatch = adapter._resolve(origins)
        if dispatch is None or not dispatch.callbacks.terminal_accepted or not adapter._attached(dispatch):
            return None
        session = adapter.session
        origin = session._origin
        if origin is None:
            return None

        def retained():
            return session._returnable(dispatch.selection) and adapter._attached(dispatch)

        source = origin._source
        try:
            result = read(*_arguments(origin)) if retained() and _current(origin, retained) else None
        except Exception:
            # Spend the return without exposing private fixture errors.
            result = None
        return adapter.return_index(source, result, origins=origins)
