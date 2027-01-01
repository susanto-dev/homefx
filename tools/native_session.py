"""Coordinate explicit local attempts for one offline recording player."""
import time
import weakref
from inspect import getattr_static
from threading import Lock

from tools.native_capture import CapturedCallbacks
from tools.native_controls import PlaybackControls
from tools.native_followup import NextOffer
from tools.native_next import next_identity
from tools.native_origin import ContinueOrigin
from tools.list_origin import ListOrigin
from tools.episode_origin import EpisodeOrigin
from tools.native_playback import LocalSelection, PlaybackResult, _blocked_owner, _candidate_files
from tools.native_series import _NextRevision, reconcile_snapshot
from tools.native_tracks import _same_control
from resources.lib.playback_events import MAX_ID, EventError


def _compact_source(labels, ask):
    """A range is navigation only. Translate the final visible index once."""
    group = None
    if len(labels) > 10:
        last = f'Sources 11–{len(labels)}' if len(labels) > 11 else 'Source 11'
        group = ask(('Sources 1–10', last))
        if type(group) is not int or group not in (0, 1):
            return -1
    start = 10 if group == 1 else 0
    page = labels[start:start + 10]
    choice = ask(page, after_range=group is not None)
    if (group is not None and type(choice) is tuple and len(choice) == 2
            and type(choice[0]) is str and choice[0] == 'range'
            and type(choice[1]) is int and choice[1] == 1 - group):
        start = choice[1] * 10
        page = labels[start:start + 10]
        choice = ask(page, after_range=True)
    return start + choice if type(choice) is int and 0 <= choice < len(page) else -1


class RecordingSession:
    """Allocate attempt IDs within this session only. Never infer a player stop.

    One harness must own the recorder and route every choice through this
    session. Retain the callback source at dispatch for that attempt, never
    look it up again to deliver a delayed notification.
    """

    def __init__(self, player, generation, cancelled, current_generation, *, clock=time.monotonic,
                 playing_file=None):
        self._player, self._generation = player, generation
        self._playing_file = playing_file
        self._cancelled, self._owner, self._clock = cancelled, current_generation, clock
        self._lock = Lock()
        self._choosing = False
        self._last_id = 0
        self._last_dispatch = self._last_episode_id = None
        self._offered = False
        self._pending = None
        self._origin = self._episode_id = None
        self._current = self._callbacks = self._controls = None

    def __reduce__(self):
        # A copy could issue the same approved successor under the same attempt ID.
        raise TypeError('noncopyable_recording_session')

    @property
    def current(self):
        with self._lock:
            return self._current

    @property
    def callbacks(self):
        with self._lock:
            return self._callbacks

    @property
    def controls(self):
        with self._lock:
            return self._controls

    def _available(self):
        # A terminal notification can arrive while a subtitle or resume
        # dialog still owns the recorder. Wait for that interaction to end.
        return not self._choosing and (self._current is None or
                                       self._current._finished and not self._current._offer_lock.locked()
                                       and not self._current._file_lock.locked())

    def _retained(self, previous):
        # The player object can stay put while its play method is rebound.
        # For proxies compare the actual callables once the successor has
        # captured its dispatch target. Never invoke a lookup in this guard.
        dispatch = previous._selected
        if dispatch is None or getattr_static(self._player, 'play', None) is not dispatch._play_control:
            return False
        successor = self._current
        if (successor is not None and successor is not previous and successor._selected is not None
                and not _same_control(dispatch._play, successor._selected._play)):
            return False
        if self._last_id == previous._attempt_id:
            return self._current is previous and previous._check_recording()
        # The successor takes session.current before its final series read.
        # Check the completed dispatch directly without polling a stopped
        # file or requiring the predecessor to own the new callback slot.
        player, reader, owner = previous._recording
        return (self._choosing and self._last_id == previous._attempt_id + 1
                and owner is not None and owner() is self and previous._session is owner
                and previous._player is self._player is player
                and previous._playing_file is self._playing_file is reader
                and (previous._file_control is None
                     or getattr_static(player, 'getPlayingFile', None) is previous._file_control)
                and previous._finished and not previous._file_lost)

    def offer_next(self, previous, candidate, prompt, recheck):
        """Bind one approval to the session's exact completed selection."""
        return self._offer_next(previous, prompt, lambda: (candidate, recheck, None))

    def offer_from_series(self, previous, successor, read_rows, prompt, *, local_policy=None, dispatch_policy=None):
        """Read mutable rows or the same replace-only NextSeries at each decision."""
        revision = None

        def current():
            return revision is None or revision.current()

        def guarded(check):
            return current() and (check is None or check() is True) and current()

        def prepare():
            completed = dict(previous._identity)
            # Validate the proposed relationship only. The series must
            # independently establish both statuses before any prompt.
            proposal = dict(completed=completed, next=successor, generation=self._generation,
                            aired=True, watched=False)
            following = next_identity(completed, proposal, self._generation)
            if (following is None or type(following.get('kind')) is not str
                    or not previous._eligible('ended') or not self._retained(previous)):
                return None, None, None

            proposal['next'] = following

            def read_snapshot(*, first=False):
                nonlocal revision
                rows = read_rows(completed['show_trakt_id'])
                if first and type(rows) is _NextRevision:
                    if not rows.matches(previous, completed, following, self._generation):
                        return None
                    revision = rows
                if revision is not None:
                    return (proposal, revision.episode_ids) if rows is revision and current() else None
                return reconcile_snapshot(completed, following, self._generation, rows)

            initial = read_snapshot(first=True)
            if initial is None:
                return None, None, None
            candidate, episode_ids = initial
            # Coordinates alone cannot prove this is the recorded episode.
            if self._episode_id is not None and episode_ids[0] != self._episode_id:
                return None, None, None

            def recheck():
                latest = read_snapshot()
                return latest[0] if latest is not None and latest[1] == episode_ids else None

            return candidate, recheck, episode_ids[1]

        # Approval, view and startup probes can withdraw a publication
        # after the final read. Never run another reader at dispatch.
        final = (lambda: guarded(dispatch_policy)) if dispatch_policy is not None else None
        return self._offer_next(previous, lambda title: current() and prompt(title), prepare,
                                local_policy=lambda: guarded(local_policy), dispatch_policy=final)

    def _offer_next(self, previous, prompt, prepare, *, local_policy=None, dispatch_policy=None):
        with self._lock:
            if (previous is None or previous is not self._current or not self._available()
                    or self._offered or self._last_id >= MAX_ID):
                return False
            self._choosing = self._offered = True
        try:
            # A series read may itself pump events. Reserve before reading,
            # without holding the session lock across any caller code.
            try:
                candidate, recheck, episode_id = prepare()
            except Exception:
                return False
            if not callable(recheck):
                return False
            owner = weakref.ref(self)

            def retained():
                session = owner()
                return session is not None and session._retained(previous)

            def read():
                return recheck() if retained() else None

            def policy():
                return (local_policy is None or local_policy() is True) and retained()

            def final():
                return dispatch_policy() is True and retained()

            identity = previous._offer_next(candidate, lambda title: retained() and prompt(title), recheck=read)
            if identity is None:
                return False
            # The episode guard runs after the approval read and can
            # process a correction. Don't publish a superseded offer.
            offer = NextOffer(previous, identity, read, local_policy=policy, episode_id=episode_id,
                              dispatch_policy=final if dispatch_policy is not None else None)
            if not offer.permitted():
                return False
            with self._lock:
                self._pending = offer
            return True
        finally:
            with self._lock:
                self._choosing = False

    def choose_next(self, previous, candidates, picker, *, origin=None, compact=False):
        """Use an approved successor once, through the same recorder as a normal choice."""
        if previous is None:
            return PlaybackResult.INVALID_INPUT
        return self._choose(None, candidates, picker, previous, origin, compact=compact)

    def return_index(self, previous, source_ref, result, *, _return_folder=False):
        """Consume a terminal selection's return target. Never read a feed or move focus."""
        with self._lock:
            if (self._origin is None or previous is not self._current
                    or self._pending is not None or not self._available()):
                return None
            # Consuming the return target also retires any delayed Next request.
            self._choosing = self._offered = True
            origin, self._origin = self._origin, None
        try:
            if not self._returnable(previous):
                return None
            # Check ownership after feed guards but before the final row comparison.
            if _return_folder:
                if type(origin) not in (ContinueOrigin, EpisodeOrigin):
                    return None
                return origin.locate(source_ref, result, final_check=lambda: self._returnable(previous), _folder=True)
            return origin.locate(source_ref, result, final_check=lambda: self._returnable(previous))
        finally:
            with self._lock:
                self._choosing = False

    def _returnable(self, previous):
        try:
            return (previous.snapshot().state in ('ended', 'stopped', 'error')
                    and _blocked_owner(self._cancelled, self._owner, self._generation) is None
                    and self._retained(previous))
        except EventError:
            return False

    def choose(self, confirmed, candidates, picker, *, origin=None, compact=False):
        """Use compact=True for a range before more than ten local choices.

        Each prompt receives display labels only. On the first file page,
        ('range', index) can switch once to the other offered range by its
        zero-based index. The new page needs a choice. Back cancels.
        """
        return self._choose(confirmed, candidates, picker, None, origin, compact=compact)

    def _choose(self, confirmed, candidates, picker, previous, origin=None, *, compact=False):
        if type(compact) is not bool:
            return PlaybackResult.INVALID_INPUT
        with self._lock:
            # Only an accepted terminal player event sets _finished. Expiry,
            # cancellation or a changed account cannot release an issued play.
            if not self._available():
                return PlaybackResult.ALREADY_ATTEMPTED
            if self._last_id >= MAX_ID:
                return PlaybackResult.STATE_UNAVAILABLE
            offer = None
            if previous is not None:
                offer = self._pending
                if offer is None or previous is not self._current or previous is not offer.previous:
                    return PlaybackResult.ALREADY_ATTEMPTED
                confirmed = offer.identity
            # Even a cancelled intervening choice supersedes the prior offer.
            self._pending = None
            self._origin = self._episode_id = None
            self._offered = False
            self._choosing = True
            self._last_id += 1
            self._current = self._callbacks = self._controls = None

        try:
            try:
                selection = LocalSelection(self._player, self._last_id, self._generation,
                                           self._cancelled, self._owner, confirmed=confirmed,
                                           candidates=candidates, clock=self._clock, playing_file=self._playing_file,
                                           _session=weakref.ref(self))
            except ValueError:
                return PlaybackResult.INVALID_INPUT

            # Every candidate was tied to the completed episode, including
            # alternatives the viewer did not pick. Reject a conflicting batch.
            if offer is not None and not set(previous._files).isdisjoint(selection._files):
                return PlaybackResult.INVALID_INPUT
            if origin is not None and (type(origin) not in (ContinueOrigin, ListOrigin, EpisodeOrigin)
                                       or origin.identity != selection._identity):
                return PlaybackResult.INVALID_INPUT

            episode_id = offer.episode_id if offer is not None else None
            # A saved return needs the exact successor from complete series
            # evidence. Coordinates alone cannot establish this binding.
            if offer is not None and origin is not None and (
                    type(origin) is not EpisodeOrigin or origin._item[-1] != episode_id):
                return PlaybackResult.INVALID_INPUT
            if type(origin) is EpisodeOrigin:
                episode_id = origin._item[-1]
            elif type(origin) is ContinueOrigin and selection._identity['kind'] == 'episode':
                episode_id = origin._item[1]

            binding = getattr_static(self._player, 'play', None) if compact else None

            def retained():
                # Even the hidden alternatives must still be authorized
                # and in the same order before mapping a visible choice.
                try:
                    return (self._player is selection._player
                            and getattr_static(self._player, 'play', None) is binding
                            and _candidate_files(candidates, selection._identity) == selection._files)
                except ValueError:
                    return False

            def show(options):
                if compact and not retained():
                    return -1
                choice = picker(options)
                return choice if not compact or retained() else -1

            def access():
                # The originating view guard can pump shutdown or an account change.
                return ((origin is None or origin.valid())
                        and _blocked_owner(self._cancelled, self._owner, self._generation) is None)

            def ask(options, *, after_range=False):
                if after_range and offer is not None:
                    # Check the view before sharing the series ID, then again
                    # before showing source formats.
                    if not access() or not retained() or not offer.permitted() or not offer.valid():
                        return -1
                if (origin is not None or after_range) and not access():
                    return -1
                return show(options) if offer is None else offer.pick(show, options, allow_range=after_range)

            def pick(labels):
                choice = _compact_source(labels, ask) if compact else ask(labels)
                if type(choice) is int and 0 <= choice < len(labels):
                    if origin is not None and not origin.valid():
                        return -1
                    if compact and not retained():
                        return -1
                    # Publish only after the one-use picker has been entered,
                    # before a synchronous AV start can arrive inside play().
                    callbacks = CapturedCallbacks(selection)
                    # Saved episodes can be corrected without moving their
                    # coordinates or fixture. Only offer a matching stop.
                    previous_dispatch = self._last_dispatch if episode_id == self._last_episode_id else None
                    controls = PlaybackControls(selection, previous_dispatch=previous_dispatch)
                    with self._lock:
                        self._current, self._callbacks, self._controls = selection, callbacks, controls
                return choice

            # A saved Next offer has interactive access checks. Complete
            # those before the last budget sample, then only poll pure flags
            # and the original recorder binding. Plain offers keep their
            # existing local policy at dispatch.
            policy = offer.local_policy if offer is not None else None
            refresh = None
            if offer is not None and offer.dispatch_policy is not None:
                refresh, policy = offer.permitted, offer.dispatch_policy

            def compact_policy():
                return (policy is None or policy() is True) and retained()

            result = selection.choose(pick, recheck_series=offer.valid if offer is not None else None,
                                      local_policy=compact_policy if compact else policy, refresh=refresh,
                                      final_check=origin.valid if origin is not None else None)
            with self._lock:
                if result in (PlaybackResult.ACCEPTED, PlaybackResult.START_UNCERTAIN):
                    # A cancelled picker spends an attempt ID but never replaces
                    # the prior dispatch. Keep identity without retaining history.
                    self._last_dispatch = weakref.ref(selection)
                    self._last_episode_id = episode_id
                    self._origin, self._episode_id = origin, episode_id
                else:
                    self._current = self._callbacks = self._controls = None
            return result
        finally:
            with self._lock:
                self._choosing = False
