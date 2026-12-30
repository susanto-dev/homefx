"""Coordinate one synthetic Trakt completion review with an explicit Next offer."""
from tools.completion_review import CompletionReview
from tools.native_playback import EventError


def review_and_offer(review, selection, successor, read_rows, prompt):
    """Return (report status, approval) after delivery of the original callback.

    Use the same review for AV start and terminal observations. Only a newly
    confirmed scrobble on a tagged end can reach the series reader. The caller
    supplies a known successor and fresh, complete synthetic series rows.
    Approval still requires a separate RecordingSession.choose_next call.
    Exclusive and correction probes must sample local state synchronously
    without pumping events or performing I/O, including at final dispatch.
    """
    return _review_and_offer(review, selection, successor, read_rows, prompt)


def _review_and_offer(review, selection, successor, read_rows, prompt, *, on_watched=None, dispatch_exclusive=None):
    if type(review) is not CompletionReview:
        raise ValueError('invalid_completion_review')
    following = dict(successor) if type(successor) is dict else None
    status = review.report(selection)
    if status == 'watched' and on_watched is not None:
        on_watched()
    if status != 'watched' or selection._identity['kind'] != 'episode' or following is None:
        return status, False

    # A terminal observation cannot accept another sample. Cancellation
    # or an account change can still invalidate the observer.
    try:
        sample = selection.snapshot()
    except EventError:
        return status, False
    if sample.state != 'ended':
        return status, False

    restart = review._restart
    exclusive = review._reporter._exclusive
    unmodified = review._unmodified

    def policy(check=exclusive):
        return (check() is True and unmodified(dict(selection._identity), selection._generation,
                                               selection._attempt_id, sample) is True
                and (restart is None or restart.owns(selection._generation)))

    def approval_policy():
        # Keep both checkpoints current through approval, source choice
        # and final dispatch without another series read.
        return policy() and (restart is None or restart.recovery() == 'idle')

    def current():
        # At the final series read the session has already reserved the
        # successor. Check the original attempt, never session.current.
        # Ownership probes can also process corrections. Verify policy
        # after the probe before sharing the series ID with the reader.
        return policy() and selection._eligible('ended') and approval_policy()

    def series(show):
        if not current():
            return None
        rows = read_rows(show)
        return rows if current() else None

    def confirm(identity):
        return current() and prompt(identity) is True

    def dispatch_policy():
        # Use the same correction sample without re-entering a saved view
        # or reopening a journal after the last startup clock reading.
        return policy(dispatch_exclusive)

    session = review._reporter._session
    return status, session.offer_from_series(selection, following, series, confirm, local_policy=approval_policy,
                                             dispatch_policy=dispatch_policy if dispatch_exclusive is not None else None)
