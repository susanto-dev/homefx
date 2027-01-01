"""One viewer decision at AV start. Fabricated reads only, no seek or write."""
from dataclasses import dataclass
from datetime import datetime

from tools.native_resume import _same_dispatch
from tools.native_session import RecordingSession
from tools.resume_choice import Activity, ResumeChoice, _utc, _edition, recommend


@dataclass(frozen=True, slots=True, repr=False)
class ResumeView:
    """Trusted fixture snapshot. Use None for unavailable Trakt or unknown stop time."""
    account: str
    fixture: str
    edition: str
    duration: float
    stopped_at: datetime | None
    trakt: Activity | None
    stopped_edition: str | None = None  # Attested for the predecessor, never inferred.
    trakt_completion: Activity | None = None  # Independent evidence on saved Video restart only.


def _recordable_view(view):
    """Only UTC or explicitly unknown clocks may reach a recorded decision."""
    return (type(view) is ResumeView and type(view.account) is str and type(view.fixture) is str
            and (view.stopped_edition is None or _edition(view.stopped_edition))
            and (view.stopped_at is None or _utc(view.stopped_at))
            and all(item is None or type(item) is Activity and (item.at is None or _utc(item.at))
                    for item in (view.trakt, view.trakt_completion)))


def prompt_resume(session, selection, *, account, as_of, read, prompt):
    """Offer verified offsets, 'beginning' and 'cancel', without applying a choice.

    Bind the original dispatch before any callbacks. The read probe supplies
    fresh media and account evidence. Only its predecessor can supply a local
    position. The picker returns an integer option index or an explicit action.
    For review_media, show relative editions and require ('confirm', index)
    instead of a plain index. Never preselect an offset across different cuts.
    """
    return _prompt_resume(session, selection, account=account, as_of=as_of, read=read, prompt=prompt)


def _prompt_resume(session, selection, *, account, as_of, read, prompt, recording=None, restart_read=None):
    stale = ('stale', None)
    if (type(session) is not RecordingSession or selection is None or selection is not session.current
            or selection._playing_file is None or type(account) is not str):
        return stale

    def attached():
        return (selection is session.current and selection._check_recording()
                and (previous is None or _same_dispatch(previous, selection)))

    def active():
        return (selection._eligible('playing') and selection._file_and_owner_active()
                and not selection._resume_closed and attached())

    def load():
        if not attached():
            return None
        view = read()
        if (type(view) is not ResumeView or type(view.account) is not str or view.account != account
                or type(view.fixture) is not str or view.fixture != selection._selected._fixture):
            return None
        if view.trakt_completion is not None and restart_read is None:
            return None
        if recording is not None and not _recordable_view(view):
            return None
        bookmark = previous.stopped_bookmark() if previous is not None else None
        local = None
        if restart_read is not None:
            # The saved Video adapter reopens private evidence with each view.
            # A completion can precede a rewatch. Let recommend compare
            # the two clocks after matching the exact local recording.
            local = restart_read()
            if (source is not None or type(local) is not Activity or not _utc(local.at) or local.at > as_of
                    or local.edition != view.edition or local.duration != view.duration):
                return None
        elif (bookmark and bookmark['identity'] == selection._identity
                and bookmark['fixture'] == view.fixture and bookmark['generation'] == selection._generation):
            if not _edition(view.stopped_edition):
                return (view, None, ResumeChoice('review_media')) if active() else None
            local = Activity(account, selection._generation, selection._identity, view.stopped_edition,
                             bookmark['duration'], view.stopped_at, bookmark['position'], True)
        choice = recommend(selection._identity, account, selection._generation,
                           view.edition, view.duration, as_of=as_of, local=local, trakt=view.trakt, review=True,
                           trakt_completion=view.trakt_completion)
        return (view, local, choice) if active() else None

    result = stale
    source = previous = confirmed = None

    def ask():
        nonlocal result, source, previous, confirmed
        # Share the native one-shot dialog and retire its separate local offer.
        with selection._lock:
            source, selection._resume_source = selection._resume_source, None
        # Hold just this predecessor until the dialog closes. Its weak
        # session link alone cannot identify a replacement file reader.
        previous = source() if source else None
        snapshot = load()
        if snapshot is None:
            return False
        choice = snapshot[2]
        review = choice.state == 'review_media' and bool(choice.media)
        if not review and choice.state not in ('suggest', 'ask'):
            result = (choice.state, None)
            return False
        view, local, _ = snapshot
        # Display only verified timestamps for the options on screen.
        times = tuple((origin, item.at if _utc(item.at) and item.at <= as_of else None)
                      for origin, item in (('local', local), ('trakt', view.trakt))
                      if item and any(label in (origin, 'both') for label, _ in choice.options))
        answer = prompt(choice, ('beginning', 'cancel'), times)
        if type(answer) is str and answer == 'cancel':
            result = ('cancelled', None)
            return False
        # A withdrawn prompt or unusable reply spends the offer. Do not
        # reopen private progress unless the viewer chose a valid action.
        beginning = type(answer) is str and answer == 'beginning'
        if not beginning:
            if review:
                if (type(answer) is not tuple or len(answer) != 2
                        or type(answer[0]) is not str or answer[0] != 'confirm'):
                    return False
                answer = answer[1]
            if type(answer) is not int or not 0 <= answer < len(choice.options):
                return False
        if not active() or load() != snapshot:
            return False
        result = ('beginning', None) if beginning else ('resume', choice.options[answer][1])
        confirmed = snapshot
        return True

    def accept():
        if not active():
            return False
        if recording is None:
            return True
        # Serialize this one in-memory decision with callback capture.
        # No player call or invented observation, even on Start over.
        with selection._lock:
            if (selection._resume_closed or selection._terminal_captured
                    or selection._sequence != selection._selected._events._sequence):
                return False
            selection._resume_closed = True
            recording.append((selection._sequence, confirmed))
            return True

    accepted = selection._offer('playing', ask, accept)
    if result[0] in ('beginning', 'resume') and accepted is not True:
        return stale
    return result
