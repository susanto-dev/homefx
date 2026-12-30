"""Connect fresh synthetic progress to one recording-only R9C decision at AV start."""
from tools.direct_selection import _title
from tools.resume_choice import _utc, recommend
from tools.resume_prompt import ResumeView
from tools.skin_progress import ProgressSnapshot
from tools.skin_source import SkinSource


def resume_local(source, callbacks, *, started_ns, as_of, read, prompt):
    """Read the same observation horizon before and after a choice and at landing.

    A card's displayed local progress is not a bookmark. Only a measured
    stop on the preceding dispatch can attest that position for this file.
    """
    if type(source) is not SkinSource or not source._lock.acquire(blocking=False):
        return 'stale', None
    try:
        return _resume(source, callbacks, started_ns, as_of, read, prompt)
    finally:
        source._lock.release()


def _resume(source, callbacks, started_ns, as_of, read, prompt):
    stale = ('stale', None)
    if not _utc(as_of) or not callable(read) or not callable(prompt):
        return stale
    current = source._recording_guard(callbacks)
    if current is None or not current() or callbacks.sequence != 1:
        return stale
    menu = source._menu
    selection = menu._local.current
    previous = menu._previous_local
    identity = selection._identity
    fixture = selection._selected._fixture
    withdrawn = False
    expected = 1

    def eligible():
        # A capture can precede delivery. Only AV start authorizes the
        # choice. Only the next independent sample can attest its landing.
        nonlocal withdrawn
        if not withdrawn and (not current() or callbacks.sequence != expected):
            withdrawn = True
        return not withdrawn

    def fresh():
        if not eligible():
            return None
        view = read()
        if (type(view) is not ProgressSnapshot or not _utc(view.as_of) or view.as_of != as_of
                or _title(view.identity) != identity
                or not source._rows._read(lambda catalogue: catalogue.belongs_to(view.account, view.generation))):
            return None
        local = view.local
        choice = recommend(identity, view.account, view.generation, view.edition, view.duration,
                           as_of=as_of, local=local, trakt=view.trakt)
        if choice.state == 'unavailable':
            return None
        if local is not None:
            bookmark = previous.stopped_bookmark() if previous is not None else None
            if (local.completed or bookmark != dict(identity=identity, generation=view.generation,
                                                     fixture=fixture, position=local.position, duration=local.duration)):
                return None
        if not eligible() or _title(view.identity) != identity:
            return None
        return ResumeView(view.account, fixture, view.edition, view.duration, local.at if local else None,
                          view.trakt, local.edition if local else None)

    def guarded_prompt(*args):
        if eligible():
            return prompt(*args)
        return None

    decision = menu.resume_local(callbacks, started_ns=started_ns, as_of=as_of, read=fresh, prompt=guarded_prompt)
    # A final card veto must also invalidate the pending landing, even
    # if a transient cancellation has cleared by the next observation.
    if not eligible():
        return stale
    expected = 2
    return decision


def observe_landing(source, callbacks, at_ns):
    """Verify a separately delivered sample. Never seek or generate player events."""
    if type(source) is not SkinSource or not source._lock.acquire(blocking=False):
        return False
    # Consume even if access has been withdrawn. The bound fresh read checks
    # the original card and account again inside the one-shot verifier.
    try:
        current = source._recording_guard(callbacks)
        return (source._menu.observe_local_landing(callbacks, at_ns)
                and current is not None and current() and callbacks.sequence == 2)
    finally:
        source._lock.release()
