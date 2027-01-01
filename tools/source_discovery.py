"""Timed source reads for a recording-only menu, using bounded fixture callbacks."""
from dataclasses import dataclass, replace
from threading import Lock
from time import monotonic_ns

from tools.direct_selection import _title
from tools.native_playback import PlaybackResult, _blocked_owner, _playback_interruption
from tools.personal_sources import _DIRECT, _group
from tools.source_grants import SourceGrants
from tools.source_handoff import SourceHandoff, _observe_grants
from resources.lib.playback_events import _integer


_FINISH = object()


@dataclass(frozen=True)
class DiscoveryTiming:
    """Cumulative reader time only. A match is not selectable until the picker opens.

    None means unobserved or unavailable. Counts are actual external reader
    invocations, including failures, not transport requests inside a reader.
    """
    first_match_ns: int | None = None
    first_personal_ns: int | None = None
    first_selectable_ns: int | None = None
    total_ns: int | None = None
    automatic_calls: int = 0
    manual_calls: int = 0


class SourceDiscovery(SourceHandoff):
    """Use one instance per synthetic profile in place of a snapshot-only handoff.

    Readers take a title copy and return at most 20 fabricated observations.
    Return [] for confirmed absence or an inapplicable group, None for unknown.
    An explicit scope ('local', 'supplied' or 'cloud') reads only that group.
    Missing items never broaden it. The picker must still select a source.
    Omit scope for the combined menu. local_only remains a legacy shortcut.
    In the offline personal menu, when_ready receives the remaining group
    names once a local or direct choice is available. Return 0 to skip
    them, 1 to keep checking, or any other reply to cancel. Only the
    early picker may return _FINISH to resume the same reader pass.
    before_group receives each personal origin and, only when a search
    is requested or automatic discovery applies, 'external'. Return True
    to continue. Cancelling ends this pass without reopening the picker.
    view_current is a local view check and must not switch accounts or
    pump player events. Check shutdown separately before sharing a title.
    """

    def __init__(self, generation, cancelled, current_generation, *, clock=monotonic_ns, **recorders):
        super().__init__(generation, cancelled, current_generation, **recorders)
        if not _integer(generation, 1):
            raise ValueError('invalid_generation')
        self._menu = Lock()
        self._clock = clock
        self._last_ns = 0
        self._empty = {}
        self._local_grants = None
        self.waits_ns = {}
        self.timing = DiscoveryTiming()

    def play_host(self, ticket, identity):
        if not self._menu.acquire(blocking=False):
            return 'busy'
        try:
            return super().play_host(ticket, identity)
        finally:
            self._menu.release()

    def _observe(self, callback, *args):
        # A later clock, view or owner probe may clear a list again.
        # Remember the first observed change until this menu closes.
        try:
            return _observe_grants(self._local_grants, callback, *args)
        finally:
            for group, rows in self._empty.items():
                if rows:
                    self._empty[group] = None

    def _selection_owner(self):
        return lambda: self._observe(self._cancelled), lambda: self._observe(self._current)

    def _blocked(self):
        if self._interruption is None:
            self._interruption = _blocked_owner(*self._selection_owner(), self._generation)
        return self._interruption

    def _view_lost(self, view_current):
        if view_current is None:
            return False
        try:
            current = self._observe(view_current)
        except Exception:
            current = None
        if current is True:
            return False
        self._interruption = PlaybackResult.CANCELLED if current is False else PlaybackResult.STATE_UNAVAILABLE
        return True

    def _view_blocked(self, view_current):
        if self._view_lost(view_current):
            return True
        # Even a successful view probe can finish during shutdown. Avoid
        # another owner callback between this check and disclosure.
        if view_current is not None:
            self._interruption = _playback_interruption(lambda: self._observe(self._cancelled))
        return self._interruption is not None

    def _now(self):
        # Use one monotonic timeline per menu, including gaps between
        # groups. Picker time is excluded from the accumulated durations.
        value = self._observe(self._clock)
        if not _integer(value, self._last_ns):
            raise ValueError('invalid_discovery_clock')
        self._last_ns = value
        return value

    def _read(self, origin, reader, title, identity, *, manual=False, view_current=None):
        # Time callbacks only, excluding user decisions. An invalid timer
        # cannot turn an unknown result into permission to search elsewhere.
        self.waits_ns[origin] = None
        try:
            start = self._now()
            # Either the picker or the final owner probe can withdraw
            # the view. Finish with a local check before sharing a title.
            if self._view_lost(view_current) or self._blocked() is not None or self._view_blocked(view_current):
                return None
            if _title(identity) != title:
                return None
            try:
                if origin == 'external':
                    # Account, view, clock and cancellation checks can all run
                    # after the menu decided to search. Do not disclose the
                    # title automatically if any absence has been withdrawn.
                    if not manual and (len(self._empty) != 3
                                       or any(rows is None for rows in self._empty.values())):
                        self._interruption = PlaybackResult.STATE_UNAVAILABLE
                        return None
                    self.timing = replace(self.timing, manual_calls=int(manual), automatic_calls=int(not manual))
                rows = self._observe(reader, title.copy())
                choices = _group(origin, rows, title, self._generation)
                if origin != 'external' and not choices:
                    self._empty[origin] = rows
            finally:
                self.waits_ns[origin] = self._now() - start
            # Detach candidates for display. Empty observations can veto
            # discovery. Tagged local grants stay live through dispatch.
            return [dict(identity=title.copy(), generation=self._generation,
                         authorized=True, fixture=fixture) for _, _, fixture in choices]
        except Exception:
            return None
        finally:
            if origin == 'external' and self._interruption is not None:
                self.waits_ns.pop(origin, None)
            else:
                duration = self.waits_ns[origin]
                total = self.timing.total_ns
                elapsed = total + duration if duration is not None and total is not None else None
                self.timing = replace(self.timing, total_ns=elapsed if _integer(elapsed) else None)

    def choose(self, identity, *, local, supplied, cloud, picker, local_only=False, scope=None,
               confirm=None, confirm_cloud=None, search=None, reviewed=False, configured=False, enabled=False,
               before_picker=None, view_current=None, local_origin=None, before_group=None,
               when_ready=None):
        if not self._menu.acquire(blocking=False):
            return 'busy', None
        try:
            # Retire the old dispatch atomically with respect to tagged
            # interactions, including a Next choice on a finished episode.
            if not self._lock.acquire(blocking=False):
                return 'busy', None
            try:
                if not self._begin_choice():
                    return 'busy', None
            finally:
                self._lock.release()
            self._interruption = None
            # A busy request did no work. Keep the active selection's measurements.
            self._last_ns = 0
            self.waits_ns = {}
            self.timing = DiscoveryTiming()
            title = _title(identity)
            if (title is None or type(local_only) is not bool or not callable(picker)
                    or local_origin is not None and self._tagged is None
                    or when_ready is not None and (not callable(when_ready) or search is not None
                                                   or self._tagged is not None)
                    or before_group is not None and not callable(before_group)
                    or before_picker is not None and not callable(before_picker)
                    or view_current is not None and not callable(view_current)):
                return 'invalid', None
            readers = dict(local=local, supplied=supplied, cloud=cloud)
            if scope is not None and (local_only or type(scope) is not str or scope not in readers):
                return 'invalid', None
            if local_only:
                scope = 'local'
            if self._tagged is not None:
                self._local_grants = SourceGrants(identity, self._generation)
                readers['local'] = self._local_grants.wrap('local', local)

            self.timing = DiscoveryTiming(total_ns=0)
            snapshots = dict(local=[], supplied=[], cloud=[])
            manual = False
            early_requested = when_ready is not None
            finish = False

            progress_error = None

            def progress(origin):
                # A progress dialog can withdraw a grant or cancel the pass.
                # Keep it outside both timestamps, including manual searches.
                if before_group is None:
                    return None
                blocked = self._blocked()
                if blocked is not None:
                    return blocked.value
                try:
                    if self._observe(before_group, origin) is not True:
                        return 'cancelled'
                except Exception:
                    return 'unavailable'
                blocked = self._blocked()
                return blocked.value if blocked is not None else None

            def external(request):
                nonlocal progress_error
                progress_error = progress('external')
                if progress_error is not None:
                    return None
                return self._read('external', search, request, identity, manual=manual,
                                  view_current=view_current)

            def guarded_picker(labels, unknown, can_search):
                nonlocal manual, finish
                if progress_error is not None or self._interruption is not None or _title(identity) != title:
                    return -1
                # View preparation can change ownership. The ownership probe
                # can in turn withdraw the saved view. Finish with a view-only
                # check so no further player poll precedes display.
                if before_picker is not None and (self._observe(before_picker) is not True
                                                  or self._blocked() is not None):
                    return -1
                if self._view_blocked(view_current):
                    return -1
                if _title(identity) != title:
                    return -1
                if labels and self.timing.first_selectable_ns is None:
                    personal = any(origin != 'external' for origin, _, _ in labels)
                    self.timing = replace(self.timing, first_selectable_ns=self.timing.total_ns,
                                          first_personal_ns=self.timing.total_ns if personal else None)
                answer = self._observe(picker, labels, unknown, can_search)
                # Remember withdrawal before the next owner probe can
                # restore the row. Finish also needs the original view.
                recording = (self._tagged is None and type(answer) is int and 0 <= answer < len(labels)
                             and labels[answer][1] in ('local', 'direct'))
                if (early_requested or recording) and self._view_blocked(view_current):
                    return -1
                if _title(identity) != title:
                    return -1
                if answer is _FINISH:
                    # Leave the handoff without selecting. Only the early
                    # menu can resume the loop, under the same discovery lock.
                    finish = True
                    return -1
                manual = can_search and type(answer) is str and answer == 'search'
                return answer

            handoff = super()._choose

            def present(*, early=False):
                for group, rows in self._empty.items():
                    if rows is None:
                        snapshots[group] = None

                result = handoff(
                    identity, **snapshots, picker=guarded_picker, confirm=confirm, confirm_cloud=confirm_cloud,
                    search=external if callable(search) and scope is None else None,
                    reviewed=reviewed, configured=configured, enabled=enabled,
                    local_origin=local_origin, local_grants=self._local_grants, local_view=view_current)
                if self._interruption is not None:
                    return self._interruption.value, None
                if progress_error is not None:
                    return progress_error, None
                if early and finish and result == ('cancelled', None):
                    return None
                return result

            for origin, reader in readers.items():
                if scope is not None and origin != scope:
                    continue
                error = progress(origin)
                if error is not None:
                    return error, None
                snapshots[origin] = self._read(origin, reader, title, identity,
                                               view_current=view_current if self._tagged is not None else None)
                blocked = self._blocked()
                if blocked is not None:
                    return blocked.value, None
                if _title(identity) != title:
                    return 'unavailable', None

                if snapshots[origin] and self.timing.first_match_ns is None:
                    self.timing = replace(self.timing, first_match_ns=self.timing.total_ns)

                # Optional early menu for the two offline recording routes.
                # Only offer it once. Never count a viewer decision as a read.
                if (when_ready is not None and scope is None and snapshots[origin]
                        and (origin == 'local' or origin == 'supplied'
                             and any(_DIRECT.fullmatch(row['fixture']) for row in snapshots[origin]))):
                    remaining = ('supplied', 'cloud') if origin == 'local' else ('cloud',)
                    if self._view_blocked(view_current):
                        return self._interruption.value, None
                    try:
                        answer = self._observe(when_ready, remaining)
                    except Exception:
                        return 'unavailable', None
                    when_ready = None
                    blocked = self._blocked()
                    if blocked is not None:
                        return blocked.value, None
                    if self._view_blocked(view_current):
                        return self._interruption.value, None
                    if type(answer) is not int or answer not in (0, 1) or _title(identity) != title:
                        return 'cancelled', None
                    if answer == 0:
                        # Unchecked groups cannot establish absence or allow
                        # an automatic search. Require an explicit choice.
                        for group in remaining:
                            snapshots[group] = None
                        result = present(early=True)
                        if result is not None:
                            return result

            return present()
        finally:
            self._local_grants = None
            self._empty.clear()
            self._menu.release()
