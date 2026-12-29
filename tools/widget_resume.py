"""One synthetic resume offer from a guarded Video widget. No seek or write."""
from dataclasses import dataclass
from datetime import datetime

from tools.direct_selection import _title
from tools.resume_choice import Activity, _utc, recommend
from tools.resume_prompt import ResumeView
from tools.widget_source import WidgetSource


@dataclass(frozen=True, slots=True, repr=False)
class WidgetProgress:
    """Fixture observation for the exact selected file at a fixed UTC horizon.

    A local observation also requires the prior recorder's measured stop.
    Display progress, percentages and a Kodi label cannot supply that evidence.
    """
    account: str
    generation: int
    identity: dict
    fixture: str
    edition: str
    duration: float
    as_of: datetime
    local: Activity | None = None
    trakt: Activity | None = None


def _view(progress, source, selection, previous, as_of):
    identity = selection._identity
    if (type(progress) is not WidgetProgress or type(progress.account) is not str
            or progress.account != source._account or type(progress.generation) is not int
            or progress.generation != source._generation or _title(progress.identity) != identity
            or type(progress.fixture) is not str or progress.fixture != selection._selected._fixture
            or not _utc(progress.as_of) or progress.as_of != as_of):
        return None
    local = progress.local
    choice = recommend(identity, progress.account, progress.generation, progress.edition, progress.duration,
                       as_of=as_of, local=local, trakt=progress.trakt)
    if choice.state == 'unavailable':
        return None
    if local is not None:
        if previous is None or local.completed or previous.stopped_bookmark() != dict(
                identity=identity, generation=progress.generation, fixture=progress.fixture,
                position=local.position, duration=local.duration):
            return None
    return ResumeView(progress.account, progress.fixture, progress.edition, progress.duration,
                      local.at if local else None, progress.trakt, local.edition if local else None)


def resume_local(source, callbacks, *, started_ns, as_of, read, prompt):
    """Offer R9C after AV start. Recheck access around progress reads and the dialog."""
    stale = ('stale', None)
    if (type(source) is not WidgetSource or type(source._account) is not str or not _utc(as_of)
            or not callable(read) or not callable(prompt) or not source._lock.acquire(blocking=False)):
        return stale
    try:
        if not source.active(callbacks):
            return stale
        menu = source._menu
        selection = menu._local.current
        if selection._resume_closed:
            return stale
        previous = menu._previous_local
        withdrawn = False
        startup = True

        def eligible():
            # The origin guard can capture an event during active(). Poll
            # only local flags after it. Landing requires a later sample.
            return (source.active(callbacks) and
                    (not startup or (not selection._resume_closed
                                     and selection._sequence == callbacks.sequence == 1)))

        def fresh():
            if withdrawn or not eligible():
                return None
            progress = read()
            if not eligible():
                return None
            return _view(progress, source, selection, previous, as_of)

        def guarded_prompt(*args):
            return prompt(*args) if eligible() else None

        decision = menu.resume_local(callbacks, started_ns=started_ns, as_of=as_of,
                                     read=fresh, prompt=guarded_prompt)
        startup = False
        # A late veto also retires the one-shot verifier's captured read.
        withdrawn = not source.active(callbacks)
        return stale if withdrawn else decision
    finally:
        source._lock.release()


def observe_landing(source, callbacks, at_ns):
    """Consume the pending verifier even on access loss. Require a separate sample."""
    if type(source) is not WidgetSource or not source._lock.acquire(blocking=False):
        return False
    try:
        return source._menu.observe_local_landing(callbacks, at_ns) and source.active(callbacks)
    finally:
        source._lock.release()
