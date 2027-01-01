"""Connect fresh synthetic progress to one recording-only R9C decision at AV start."""
from tools.direct_selection import _title
from tools.resume_choice import _utc, recommend
from tools.resume_prompt import ResumeView, _recordable_view
from tools.skin_progress import ProgressSnapshot
from tools.skin_source import SkinSource


def resume_local(source, callbacks, *, started_ns, as_of, read, prompt, confirm=None):
    """Read the same observation horizon before and after a choice and at landing.

    A card's displayed local progress is not a bookmark. Only a measured
    stop on the preceding dispatch can attest that position for this file.
    With confirm supplied, a media review requires a row index followed
    by a separate yes/no decision under the same one-shot reservation.
    """
    if type(source) is not SkinSource or not source._lock.acquire(blocking=False):
        return 'stale', None
    try:
        return _resume(source, callbacks, started_ns, as_of, read, prompt, confirm)
    finally:
        source._lock.release()


def _resume(source, callbacks, started_ns, as_of, read, prompt, confirm):
    stale = ('stale', None)
    if (not _utc(as_of) or not callable(read) or not callable(prompt)
            or confirm is not None and not callable(confirm)):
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
    initial = None
    episode, card = source._episode, source._return[1]
    retained = None

    def same_episode():
        # No interactive probe after the last recorder check. Keep the
        # original episode ID and displayed title, not just its numbers.
        try:
            return episode is source._episode and (retained is None or retained())
        except Exception:
            return False

    def eligible():
        # A capture can precede delivery. Only AV start authorizes the
        # choice. Only the next independent sample can attest its landing.
        nonlocal withdrawn
        if not withdrawn and (not current() or callbacks.sequence != expected or callbacks._seek_captured
                              or not same_episode()):
            withdrawn = True
        return not withdrawn

    media = None

    def fresh():
        nonlocal initial, media, retained, withdrawn
        if not eligible():
            return None
        if identity['kind'] == 'episode':
            # Reconcile before each private progress read. A corrected
            # series can legitimately reuse the same season and number.
            checked = episode._checked_identity(source._rows, card, final_check=current) if episode else None
            if (checked is None or checked[0] != identity or episode is not source._episode
                    or callbacks.sequence != expected or callbacks._seek_captured):
                withdrawn = True
                return None
            retained = checked[1]
            if expected == 2:
                source._landing_episode_guard = same_episode
        view = read()
        if (type(view) is not ProgressSnapshot or view.trakt_completion is not None
                or not _utc(view.as_of) or view.as_of != as_of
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
        evidence = ResumeView(view.account, fixture, view.edition, view.duration, local.at if local else None,
                              view.trakt, local.edition if local else None)
        if confirm is not None:
            # ResumeView omits the predecessor's measured offset and duration.
            if not _recordable_view(evidence):
                return None
            if initial is None:
                initial = evidence, local
            elif initial != (evidence, local):
                return None
        media = view.edition, view.duration
        return evidence

    def guarded_prompt(choice, actions, times):
        nonlocal withdrawn
        if not eligible():
            return None
        answer = prompt(choice, actions, times)
        if confirm is None or not choice.media or type(answer) is str:
            return answer
        if type(answer) is not int or not 0 <= answer < len(choice.options):
            return None
        # The picker may pump events or change evidence without changing
        # any visible label. The native prompt reads again after approval.
        if fresh() is None:
            withdrawn = True
            return None
        approved = confirm(choice, times, answer)
        if approved is False:
            return 'cancel'
        return ('confirm', answer) if approved is True else None

    decision = menu.resume_local(callbacks, started_ns=started_ns, as_of=as_of, read=fresh, prompt=guarded_prompt)
    if decision[0] in ('resume', 'beginning'):
        source._resume_media = media
    # A final card veto must also invalidate the pending landing, even
    # if a transient cancellation has cleared by the next observation.
    if not eligible():
        return stale
    # Landing opens fresh evidence. Do not pin the entire series in
    # memory while waiting for a timer or reject an equivalent refresh.
    retained = None
    expected = 2
    return decision


def observe_landing(source, callbacks, at_ns):
    """Verify a separately delivered sample. Never seek or generate player events."""
    if type(source) is not SkinSource or not source._lock.acquire(blocking=False):
        return False
    menu = source._menu
    # Consume even if access has been withdrawn. The bound fresh read checks
    # the original card and account again inside the one-shot verifier.
    try:
        current = source._recording_guard(callbacks)
        if (current is not None and not callbacks._seek_captured
                and menu.observe_local_landing(callbacks, at_ns)
                and current() and (source._saved_guard is None or source._saved_guard())
                and (source._landing_episode_guard is None or source._landing_episode_guard())
                and callbacks.sequence == 2 and not callbacks._seek_captured):
            source._landed = True
            return True
        return False
    finally:
        # The saved guard owns a full Video list. Release it after the
        # one-shot verifier is consumed, even on a mismatched sample.
        # An unrelated callback must leave a pending landing intact.
        if source._menu is menu and menu._landing is None:
            source._saved_guard = None
        source._landing_episode_guard = None
        source._lock.release()
