"""Reopen saved Video evidence for one recording from the Home or Search remote."""
from tools.personal_sources import _grant
from tools.resume_choice import _utc
from tools.resume_prompt import ResumeView
from tools.skin_local_progress import _saved_evidence
from tools.skin_startup import _answer, _menu


def choose_saved(source, callbacks, home, restart, started_ns, as_of, picker, confirm, grant, chosen, **readers):
    """Keep the shared dialog reservation through manual selection and confirmation."""
    if (not _utc(as_of) or not callable(picker) or confirm is not None and not callable(confirm)
            or source._rows is not home.rows or not source._lock.acquire(blocking=False)):
        return 'stale', None
    try:
        return _choose(source, callbacks, home, restart, started_ns, as_of, picker, confirm, grant, chosen, readers)
    finally:
        source._lock.release()


def _choose(source, callbacks, home, restart, started_ns, as_of, picker, confirm, grant, chosen, readers):
    stale = ('stale', None)
    current = source._recording_guard(callbacks)
    if current is None or not current() or callbacks.sequence != 1:
        return stale
    selection = callbacks._selection
    fixture = selection._selected._fixture
    _, card = source._return
    episode = source._episode
    initial = None
    withdrawn = False
    expected = 1

    def same_pin():
        return chosen is None or chosen.current(home)

    def retained():
        return initial is not None and initial[4]() and same_pin() and callbacks.sequence == expected

    def eligible():
        nonlocal withdrawn
        if not withdrawn:
            try:
                withdrawn = (not current() or not same_pin() or callbacks.sequence != expected
                             or initial is not None and not retained() or callbacks._seek_captured
                             or _grant(grant, selection._identity, selection._generation)['fixture'] != fixture)
            except (OSError, ValueError):
                withdrawn = True
        return not withdrawn

    def fresh():
        # One read supplies the complete pair. Never combine observations
        # from different journal revisions, even if both labels look alike.
        nonlocal initial, withdrawn
        if not eligible():
            return None
        evidence = _saved_evidence(home, card, restart, episode=episode, grant=grant, as_of=as_of, **readers)
        if evidence is None or initial is not None and evidence[:4] != initial[:4]:
            withdrawn = True
            return None
        progress, path, _, _, _ = evidence
        if path != fixture or progress.identity != selection._identity or progress.local is None:
            withdrawn = True
            return None
        initial = evidence
        # The recording prompt and landing both consume the view and
        # local stop consecutively. Only pure field checks separate them.
        # Run the post-read veto once, at the end of the pair in local().
        return ResumeView(progress.account, fixture, progress.edition, progress.duration, None,
                          progress.trakt, trakt_completion=progress.trakt_completion)

    def local():
        return initial[0].local if initial is not None and eligible() else None

    def prompt(choice, actions, times):
        if not eligible():
            return None
        answer = _answer(choice, actions, times, picker)
        if confirm is None or not choice.media or type(answer) is str:
            return answer
        # Separate review bypasses the native loader. Finish the pair before
        # disclosing the confirmation, including the recorder veto.
        if type(answer) is not int or not 0 <= answer < len(choice.options) or fresh() is None or local() is None:
            return None
        approved = confirm(_menu(choice, times), answer)
        if approved is False:
            return 'cancel'
        return ('confirm', answer) if approved is True else None

    decision = source._menu._resume(callbacks, started_ns, as_of, fresh, prompt,
                                    provider=False, restart_read=local)
    if decision[0] in ('resume', 'beginning'):
        source._resume_media = readers['edition'], readers['duration']
    if not eligible():
        return stale
    if decision[0] in ('resume', 'beginning'):
        source._saved_guard = retained
    expected = 2
    return decision
