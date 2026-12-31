"""Offline rehearsal of one local Kodi dispatch. Never packaged with either add-on.

The harness supplies a recording player and a previously confirmed identity/file
pair. Fixture names are synthetic, never opened or resolved. A real adapter would
need both an authorized media picker and a way to correlate Kodi callbacks.
"""
import re
import sys
import time
from inspect import getattr_static
from pathlib import Path
from threading import Lock
from types import MethodType

from tools.native_next import next_identity
from tools.native_tracks import _same_control, _valid_track_filter, pick_track

_ADDON = str(Path(__file__).resolve().parents[1] / 'addons/plugin.video.homefx')
if _ADDON not in sys.path:
    sys.path.insert(0, _ADDON)
from resources.lib.playback import PlaybackResult, _metadata
from resources.lib.playback_events import EventError, EventResult, Observation, PlaybackEvents, _integer


def _check_fixture(fixture):
    if (type(fixture) is not str or
            not re.fullmatch(r'/homefx-rehearsal/[A-Za-z0-9_-]{1,64}\.(mkv|mp4)', fixture)):
        raise ValueError('invalid_local_fixture')


def _partial_sample(position, duration):
    return duration is not None and PlaybackEvents._sample(position, duration) and 0 < position < duration


def _playback_interruption(cancelled):
    try:
        stopped = cancelled()
    except Exception:
        return PlaybackResult.STATE_UNAVAILABLE
    if stopped is False:
        return None
    return PlaybackResult.CANCELLED if stopped is True else PlaybackResult.STATE_UNAVAILABLE


def _blocked_owner(cancelled, current_generation, expected):
    blocked = _playback_interruption(cancelled)
    if blocked is not None:
        return blocked
    try:
        current = current_generation()
        if type(current) is not int or current != expected:
            return PlaybackResult.SESSION_CHANGED
    except Exception:
        return PlaybackResult.STATE_UNAVAILABLE
    # The generation probe can itself pump a cancellation.
    return _playback_interruption(cancelled)


class NativePlayback:
    """A single confirmed selection and its explicitly tagged player events.

    The injected guards must be bounded and read-only. The one-use lock covers
    this attempt only. A concurrent account change cannot undo an issued play.
    """

    def __init__(self, player, attempt_id, generation, cancelled, current_generation,
                 *, confirmed, fixture, clock=time.monotonic):
        _check_fixture(fixture)
        self._identity = _metadata(confirmed)
        self._fixture = fixture
        self._play = player.play
        self._play_control = getattr_static(player, 'play', None)
        # No call can be issued without a callable. Do not reserve the
        # recorder waiting for callbacks from an impossible dispatch.
        if not callable(self._play):
            raise ValueError('invalid_recording_player')
        self._events = PlaybackEvents(attempt_id, generation, cancelled, current_generation, clock)
        self._cancelled = cancelled
        self._current, self._generation = current_generation, generation
        self._lock = Lock()
        self._used = self._issued = False

    def __reduce__(self):
        # A second dispatch would share the first dispatch's event observer.
        raise TypeError('noncopyable_playback')

    def _blocked(self, final_check=None):
        try:
            # The ownership probe may clear widget preferences, so check the
            # view twice. Recheck the startup budget after each local guard.
            view_checks = 2 if final_check is not None else 0
            for checked in range(view_checks + 1):
                state = self.snapshot().state
                if state in {'cancelled', 'expired', 'session_changed'}:
                    return PlaybackResult(state)
                if state == 'unavailable':
                    return PlaybackResult.STATE_UNAVAILABLE
                if checked < view_checks and final_check() is not True:
                    return PlaybackResult.CANCELLED
        except Exception:
            return PlaybackResult.STATE_UNAVAILABLE
        # The clock or view guard can pump a cancellation or account change.
        # Read ownership last on both sides of the player call.
        return _blocked_owner(self._cancelled, self._current, self._generation)

    def dispatch(self, metadata, *, final_check=None, local_policy=None, refresh=None):
        """Consume this attempt, even on mismatch, cancellation or lost acknowledgement."""
        with self._lock:
            if self._used:
                return PlaybackResult.ALREADY_ATTEMPTED
            self._used = True
        try:
            if _metadata(metadata) != self._identity:
                return PlaybackResult.INVALID_INPUT
        except ValueError:
            return PlaybackResult.INVALID_INPUT

        blocked = self._blocked(final_check)
        if blocked is not None:
            return blocked

        if refresh is not None:
            # Saved Next can poll two interactive views and a private
            # journal. Include all of that in the AV startup budget.
            try:
                if refresh() is not True:
                    return PlaybackResult.CANCELLED
            except Exception:
                return PlaybackResult.STATE_UNAVAILABLE
            blocked = self._blocked()
            if blocked is not None:
                return blocked

        # The final generation probe can pump a manual correction. Only a
        # bounded, non-pumping local policy sample may follow that probe.
        # This cannot exclude changes concurrent with the player call.
        if local_policy is not None:
            try:
                if local_policy() is not True:
                    return PlaybackResult.CANCELLED
            except Exception:
                return PlaybackResult.STATE_UNAVAILABLE

        # A correlated start can arrive inside play(), even if the call raises.
        self._issued = True
        try:
            result = self._play(item=self._fixture)
        except Exception:
            return PlaybackResult.START_UNCERTAIN
        if result is not None or self._blocked() is not None:
            return PlaybackResult.START_UNCERTAIN
        # The last owner check can pump a callback after the snapshot.
        # A real terminal event is distinct from losing observation.
        if not self._still_observed('waiting', 'playing', 'paused', 'stopped', 'ended', 'error'):
            return PlaybackResult.START_UNCERTAIN
        # Kodi's void return says nothing about AV start or eventual completion.
        return PlaybackResult.ACCEPTED

    def _still_observed(self, *states):
        # An ownership check can pump a callback that invalidates the earlier
        # snapshot. Never wait on an in-flight observer or run another probe.
        events = self._events
        if not events._lock.acquire(blocking=False):
            return False
        try:
            return events._state in states
        finally:
            events._lock.release()

    def observe(self, attempt_id, generation, sequence, event, position=None, duration=None):
        """Only forward events tagged by the harness, never infer tags from the latest selection."""
        if not self._issued:
            return EventResult.STALE
        return self._events.observe(attempt_id, generation, sequence, event, position, duration)

    def snapshot(self):
        return self._events.snapshot()


def _candidate_files(candidates, identity):
    # Validate the entire synthetic batch before presenting any choice. The
    # harness supplies authorization explicitly. A filename never establishes it.
    if type(candidates) not in (tuple, list) or len(candidates) > 20:
        raise ValueError('invalid_candidate_list')
    files = []
    for candidate in candidates:
        if (type(candidate) is not dict or set(candidate) != {'identity', 'fixture', 'authorized'}
                or candidate['authorized'] is not True or _metadata(candidate['identity']) != identity):
            raise ValueError('invalid_candidate')
        fixture = candidate['fixture']
        _check_fixture(fixture)
        if fixture in files:
            raise ValueError('duplicate_candidate')
        files.append(fixture)
    return tuple(files)


class LocalSelection:
    """One explicit picker decision, including when only one source qualifies.

    The picker receives an immutable tuple of display labels and returns a
    zero-based index or -1 for Back. Only the selected attempt receives events.
    The AV startup clock starts after selection, not while the user decides.
    """

    def __init__(self, player, attempt_id, generation, cancelled, current_generation,
                 *, confirmed, candidates, clock=time.monotonic, playing_file=None, _session=None):
        if (not _integer(attempt_id, 1) or not _integer(generation)
                or (playing_file is not None and not callable(playing_file))
                or not all(callable(f) for f in (cancelled, current_generation, clock))):
            raise ValueError('invalid_selection_configuration')
        self._identity = _metadata(confirmed)
        self._session = _session
        self._playing_file = playing_file
        self._recording = player, playing_file, _session
        # A supplied probe can be independent of the player. Only pin a
        # player method when the outgoing recording actually uses it.
        control = getattr_static(player, 'getPlayingFile', None)
        self._file_control = None
        if (control is playing_file or type(playing_file) is MethodType
                and playing_file.__self__ is player and playing_file.__func__ is control):
            self._file_control = control
        self._file_lock = Lock()
        self._file_lost = False
        self._files = _candidate_files(candidates, self._identity)
        self._player, self._attempt_id, self._clock = player, attempt_id, clock
        self._cancelled, self._current, self._generation = cancelled, current_generation, generation
        self._lock, self._used = Lock(), False
        self._sequence = 0
        self._selected = None
        self._dispatched = False
        self._pending_start = None
        self._offer_lock = Lock()
        self._subtitle_busy = False
        self._offered = set()
        self._resume_closed = False
        self._seeking = False
        self._pending_seek = None
        # None accepts ordinary tagged observations. Timer-bound fixtures
        # use zero for idle or the exact sample awaiting final pair checks.
        self._pending_timer = None
        self._terminal_captured = False
        self._finished = False

    def __reduce__(self):
        # Only the original selection receives callbacks that close resume.
        raise TypeError('noncopyable_selection')

    def choose(self, picker, *, recheck_series=None, final_check=None, local_policy=None, refresh=None):
        with self._lock:
            if self._used:
                return PlaybackResult.ALREADY_ATTEMPTED
            self._used = True
        blocked = _blocked_owner(self._cancelled, self._current, self._generation)
        if blocked is not None:
            return blocked
        if not self._files:
            return PlaybackResult.SOURCE_MISSING
        labels = tuple(f'Source {index} ({path[-3:].upper()})'
                       for index, path in enumerate(self._files, 1))
        try:
            # Bind the dispatch target before the dialog, without starting
            # the AV timeout until a source has actually been selected.
            play = self._player.play
            binding = getattr_static(self._player, 'play', None)
            choice = picker(labels)
        except Exception:
            return PlaybackResult.STATE_UNAVAILABLE
        blocked = _blocked_owner(self._cancelled, self._current, self._generation)
        if blocked is not None:
            return blocked
        if type(choice) is not int or not -1 <= choice < len(labels):
            return PlaybackResult.INVALID_INPUT
        if (choice == -1 or not self._check_recording()
                or getattr_static(self._player, 'play', None) is not binding):
            return PlaybackResult.CANCELLED
        try:
            self._selected = NativePlayback(self._player, self._attempt_id, self._generation,
                                            self._cancelled, self._current, confirmed=self._identity,
                                            fixture=self._files[choice], clock=self._clock)
        except Exception:
            return PlaybackResult.STATE_UNAVAILABLE
        # A series read can consume the startup budget. Run it after setup
        # but before dispatch checks the deadline and the original view.
        if recheck_series is not None:
            try:
                if recheck_series() is not True:
                    return PlaybackResult.CANCELLED
            except Exception:
                return PlaybackResult.STATE_UNAVAILABLE

        def bound():
            # Never redirect the pick or use a detached recorder after
            # setup, series checks or the last local policy sample.
            return ((local_policy is None or local_policy() is True) and self._check_recording()
                    and getattr_static(self._player, 'play', None) is binding
                    and _same_control(play, self._selected._play))

        result = self._selected.dispatch(self._identity, final_check=final_check, local_policy=bound, refresh=refresh)
        with self._lock:
            self._dispatched = result in (PlaybackResult.ACCEPTED, PlaybackResult.START_UNCERTAIN)
            start, self._pending_start = self._pending_start, None
        if result == PlaybackResult.ACCEPTED:
            # A callback can still be checking the file inside play().
            # Never wait on a probe or try to revive a lost binding.
            if self._file_lock.locked() or self._file_lost:
                return PlaybackResult.START_UNCERTAIN
            # Only the tagged recorder supplies this timed observation.
            # Ownership and file checks may run callbacks, outside the lock.
            if start is not None and self._sequence == 1 and not start():
                return PlaybackResult.START_UNCERTAIN
        return result

    def _check_recording(self):
        """Retire a changed binding without polling the recorder or taking a session lock."""
        player, reader, owner = self._recording
        if self._player is not player or self._playing_file is not reader or self._session is not owner:
            self._file_lost = True
        elif self._file_control is not None and getattr_static(player, 'getPlayingFile', None) is not self._file_control:
            self._file_lost = True
        elif owner is not None:
            session = owner()
            if (session is None or session._current is not self or session._player is not player
                    or session._playing_file is not reader):
                self._file_lost = True
        return not self._file_lost

    def _check_file(self):
        """Veto a mismatched file. Even an exact match cannot identify a replay."""
        if not self._check_recording():
            return EventResult.STALE
        if self._playing_file is None:
            return None
        if not self._file_lock.acquire(blocking=False):
            return EventResult.BUSY
        try:
            if not self._file_lost:
                try:
                    actual = self._playing_file()
                    if type(actual) is not str or actual != self._selected._fixture:
                        self._file_lost = True
                except Exception:  # noqa: BLE001 - never expose player errors or private paths
                    self._file_lost = True
            return None if self._check_recording() else EventResult.STALE
        finally:
            self._file_lock.release()

    def observe(self, attempt_id, generation, sequence, event, position=None, duration=None):
        if self._selected is None or not self._selected._issued:
            return EventResult.STALE
        if self._seeking and type(event) is str and event == 'sample':
            return EventResult.STALE
        # Never query the new file for an old callback. Stop and error remain
        # deliverable even when the recorder can no longer report a file.
        events = self._selected._events
        if (type(event) is str and event in events._EVENTS
                and _integer(attempt_id, 1) and attempt_id == self._attempt_id
                and _integer(generation) and generation == self._generation
                and _integer(sequence, 1) and sequence > events._sequence
                and events._state not in events._TERMINAL):
            if event in {'stopped', 'error'}:
                # Release the attempt but never export a detached bookmark.
                self._check_recording()
            else:
                blocked = self._check_file()
                if blocked is not None:
                    return blocked
                if event == 'sample' and self._pending_timer is not None:
                    # Hide the new position before the observer can publish
                    # it. A final guard may reject the pair after delivery.
                    with self._lock:
                        self._pending_timer = sequence
        result = self._selected.observe(attempt_id, generation, sequence, event, position, duration)
        # A pause/resume pair can restore "playing" while a prompt is open.
        # Once the viewer interacts or we sample progress, never rewind them.
        if result == EventResult.ACCEPTED:
            # The observer can pump another change during its ownership
            # check. Preserve the event but retire detached evidence.
            self._check_recording()
            with self._lock:
                # Explicitly tagged events and the capture handle share one
                # counter. A delayed delivery cannot rewind pending captures.
                self._sequence = max(self._sequence, sequence)
                if event != 'av_started':
                    self._resume_closed = True
                if event in {'ended', 'stopped', 'error'}:
                    self._finished = True
        return result

    def snapshot(self):
        sample = self._selected.snapshot() if self._selected is not None else None
        # The observer can accept a pair before the recorder validates its
        # readers. Never export it or a pre-scrub stop as verified progress.
        if self._pending_timer or (self._pending_seek is not None and sample.state in ('stopped', 'ended')):
            return Observation(sample.state)
        return sample

    def _attached(self):
        # Standalone selections have no session. Retained UI and callback
        # handles must not keep an abandoned recorder's controls alive.
        return self._session is None or self._session() is not None

    def _control_owner(self):
        return (_blocked_owner(self._cancelled, self._current, self._generation) is None
                and self._attached())

    def _recording_started(self):
        return self._dispatched and self._attached() and self.snapshot().state in {'playing', 'paused'}

    def _recording_active(self):
        return self._recording_started() and self._file_and_owner_active()

    def _file_and_owner_active(self):
        if not self._attached() or self._terminal_captured or self._check_file() is not None:
            return False
        # The owner probe can detach the player or file reader even on the
        # final confirmation. Recheck the binding without polling either.
        return (self._control_owner() and self._check_recording()
                and not self._finished and not self._terminal_captured
                and self._verified_observation('playing', 'paused'))

    def _verified_observation(self, *states):
        # An ownership probe can start a callback still checking a changed
        # file before the observer sees the event. Never wait or act on it.
        return (self._selected._still_observed(*states)
                and not self._file_lock.locked() and not self._file_lost)

    def _subtitle_active(self):
        # An ownership check can switch the file without a tagged stop.
        # Confirm once, including shutdown and ownership after the file read.
        return self._recording_active() and (self._playing_file is None or self._file_and_owner_active())

    def _manual_subtitles(self, requested, attempt_id, generation, action, *, track=False):
        if requested is not True:
            return 'ignored'
        if (not _integer(attempt_id, 1) or attempt_id != self._attempt_id
                or not _integer(generation) or generation != self._generation):
            return 'stale'
        if not self._offer_lock.acquire(blocking=False):
            return 'busy'
        dispatched = False
        try:
            if not self._subtitle_active():
                return 'stale'
            self._resume_closed = True
            # Keep the reservation visible through stream reads and setters,
            # even when a visibility change needs no dialog.
            self._subtitle_busy = True
            result = action()
            # Neither a veto nor an uncertain setter can become successful
            # on another probe. The observer may still be handling a callback.
            if result in ('stale', 'uncertain'):
                return result
            # A search result alone does not prove a setter was issued.
            dispatched = result == 'recorded' or (track and result == 'selected')
            if self._subtitle_active():
                return result
            return 'uncertain' if dispatched else 'stale'
        except Exception:  # noqa: BLE001 - private player and dialog errors stay local
            return 'uncertain' if dispatched else 'unavailable'
        finally:
            self._subtitle_busy = False
            self._offer_lock.release()

    def select_subtitle(self, picker, *, attempt_id, generation, requested, preferred=None,
                        guard=None, prepare=None, compact=False, language=None):
        """Choose a simulated local track. A missing track never opens search."""
        if requested is True and language is not None and not _valid_track_filter(compact, language):
            return 'invalid'

        def active():
            # Check any adapter binding inside each stream probe, before
            # pick_track compares the mutable values with its snapshot.
            return self._subtitle_active() and (guard is None or guard() is True)

        def choose():
            return pick_track(self._player, picker, active, preferred, prepare=prepare,
                              compact=compact, language=language)

        return self._manual_subtitles(requested, attempt_id, generation, choose, track=True)

    def search_subtitles(self, open_dialog, *, attempt_id, generation, requested):
        """Rehearse one viewer-initiated search with a zero-argument dialog recorder.

        The outcomes are fabricated by the harness. Kodi owns any pause,
        resume or service interaction. Never pass a title or path to the dialog.
        """
        def search():
            result = open_dialog()
            if type(result) is str and result in {'selected', 'cancelled', 'no_match'}:
                return result
            if type(result) is int:
                return {401: 'login_required', 406: 'quota', 429: 'throttled'}.get(result, 'unavailable')
            return 'unavailable'

        return self._manual_subtitles(requested, attempt_id, generation, search)

    def _eligible(self, state):
        if not self._dispatched or not self._attached() or self.snapshot().state != state:
            return False
        if state == 'playing' and (self._resume_closed or self._check_file() is not None):
            return False
        if not self._control_owner():
            return False
        return (state == 'ended' or not self._resume_closed) and self._verified_observation(state)

    def _offer(self, state, ask, accept):
        # Never wait on or nest dialogs. The prompt may pump player events.
        if not self._offer_lock.acquire(blocking=False):
            return None
        try:
            if state in self._offered or not self._eligible(state):
                return None
            self._offered.add(state)
            if ask() is True and self._eligible(state):
                return accept()
        except Exception:
            # An uncertain prompt or seek is consumed, never replayed.
            return None
        finally:
            self._offer_lock.release()
        return None

    def stopped_bookmark(self):
        """Copy the last measured partial sample after a correlated stop, for this profile only."""
        if not self._dispatched or not self._attached() or self._file_lost or self._file_lock.locked():
            return None
        try:
            stopped = self.snapshot()
        except EventError:
            return None
        if (stopped.state != 'stopped' or not _partial_sample(stopped.position, stopped.duration)
                or not self._control_owner() or not self._selected._still_observed('stopped')):
            return None
        return {'identity': dict(self._identity), 'generation': self._generation,
                'fixture': self._selected._fixture, 'position': stopped.position, 'duration': stopped.duration}

    def offer_resume(self, bookmark, prompt, seek):
        """Standalone fixtures only. Session bookmarks require a live ResumeTransfer."""
        if self._session is not None:
            return False
        return self._offer_resume(bookmark, prompt, seek)

    def _offer_resume(self, bookmark, prompt, seek):
        """Offer a matching partial bookmark at AV start. Never infer a sample from a seek."""
        if (self._selected is None or type(bookmark) is not dict or
                set(bookmark) != {'identity', 'generation', 'fixture', 'position', 'duration'}):
            return False
        try:
            identity = _metadata(bookmark['identity'])
        except ValueError:
            return False
        position, duration = bookmark['position'], bookmark['duration']
        if (identity != self._identity or type(bookmark['fixture']) is not str
                or bookmark['fixture'] != self._selected._fixture
                or not _integer(bookmark['generation']) or bookmark['generation'] != self._generation
                or not _partial_sample(position, duration)):
            return False

        def request_seek():
            # The final ownership check can switch files after the bookmark
            # was revalidated. Confirm once before taking the capture lock.
            if self._playing_file is not None and not self._file_and_owner_active():
                return False
            # Serialize the last resume veto with callback capture. Allow stop
            # and error delivery even when the seek loses its acknowledgement.
            with self._lock:
                if self._resume_closed or not self._attached():
                    return False
                self._seeking = True
            try:
                return seek(position) is None
            finally:
                with self._lock:
                    self._seeking = False

        return self._offer('playing', lambda: prompt(position), request_seek) is True

    def offer_next(self, candidate, prompt, *, recheck=None):
        """Standalone offers only. The recording session owns its prompt and reread."""
        if self._session is not None:
            return None
        return self._offer_next(candidate, prompt, recheck=recheck)

    def _offer_next(self, candidate, prompt, *, recheck):
        """Optionally reread offline evidence after approval. Never dispatch the successor."""
        identity = next_identity(self._identity, candidate, self._generation)
        if identity is None:
            return None

        def confirm():
            if prompt(dict(identity)) is not True:
                return False
            if recheck is None:
                return True
            # Keep the reread inside the one-use offer. Both callbacks can
            # change ownership, so _offer checks eligibility again afterwards.
            return (self._eligible('ended')
                    and next_identity(self._identity, recheck(), self._generation) == identity)

        return self._offer('ended', confirm, lambda: identity)
