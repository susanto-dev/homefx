"""Reconcile one saved Video episode with an explicitly supplied offline successor."""
from dataclasses import replace

from tools.direct_selection import _title
from tools.local_restart import LocalRestart
from tools.personal_sources import _group
from tools.reporting_restart import HISTORY_FILE, ReportingRestart, _ReportRevision, _stamp
from tools.resume_choice import _utc, recommend
from tools.skin_episodes import SeriesSnapshot, _EpisodeRevision
from tools.skin_local_progress import _saved_evidence
from tools.skin_playlists import _scope


class _SavedNext:
    """One confirmation and source journey. Hold only guarded local fixture observations."""

    def __init__(self, home, episode, chosen, restart, reporting, successor, series, cancelled, **options):
        self._home, self._episode, self._chosen = home, episode, chosen
        self._restart, self._reporting = restart, reporting
        self._successor = _title(successor)
        self._series, self._cancelled, self._options = series, cancelled, options
        self._evidence = self._stamp = None

    def __reduce__(self):
        raise TypeError('private_progress')

    def _journals(self):
        path = self._reporting._path
        return _stamp(path), _stamp(path.with_name(HISTORY_FILE))

    def _open(self):
        # As in next_identity, order can veto an impossible pair before
        # opening private journals. Only full reconciliation can accept it.
        season, number = self._episode._episode[:2]
        if (self._successor['kind'] != 'episode' or season == 0
                or self._successor['show_trakt_id'] != self._episode._details._title_id
                or (self._successor['season'], self._successor['episode']) <= (season, number)):
            return False
        account, generation = self._home._scope
        reporting = self._reporting
        if (type(self._restart) is not LocalRestart or type(reporting) is not ReportingRestart
                or self._restart._path.parent != self._home._store._path.parent
                or not self._restart._owns(account, generation)
                or reporting._path.parent != self._home._store._path.parent
                or not reporting.matches(account, generation) or reporting.recovery() != 'idle'):
            return False
        # Recheck under the reporting and history reservations after sampling
        # their revisions. A correction even back to idle needs a fresh offer.
        self._stamp = self._journals()
        if reporting.recovery() != 'idle' or self._stamp != self._journals():
            return False
        self._evidence = _saved_evidence(self._home, self._episode._details, self._restart,
                                         episode=self._episode, **self._options)
        return self._evidence is not None

    def retained(self, revision=None):
        # Only the terminal observation may follow its own report. Ordinary
        # checks (including reentry) always require the original idle journal.
        if (not self._evidence[4]() or self._chosen is not None and not self._chosen.current(self._home)
                or not self._reporting.matches(*self._home._scope)):
            return False
        report, history = self._journals()
        if revision is None:
            return self._stamp == (report, history)
        return (type(revision) is _ReportRevision and history == self._stamp[1]
                and revision.retains(self, self._reporting._path, self._stamp[0], report))

    def __call__(self):
        if (self._successor is None or self._cancelled() is not False
                or self._chosen is not None and not self._chosen.current(self._home)
                or self._evidence is None and (not self._open() or self._cancelled() is not False)
                or not self.retained()):
            return None
        progress = self._evidence[0]
        choice = recommend(progress.identity, progress.account, progress.generation, progress.edition,
                           progress.duration, as_of=progress.as_of, local=progress.local, trakt=progress.trakt,
                           trakt_completion=progress.trakt_completion)
        if (choice.state != 'completed'
                or any(item is not None and item.completed and (not _utc(item.at) or item.at > progress.as_of)
                       for item in (progress.local, progress.trakt, progress.trakt_completion))):
            return None
        view = self._series()
        if (type(view) not in (SeriesSnapshot, _EpisodeRevision) or not _scope(view.account, view.generation)
                or (view.account, view.generation) != self._home._scope
                or not _utc(view.as_of) or view.as_of != progress.as_of):
            return None
        series = view if type(view) is _EpisodeRevision else view.series
        return replace(progress, successor=self._successor.copy(), series=series)

    def current(self, details, completed):
        # Matching coordinates do not identify a replaced episode. Compare
        # the exact aired option whose Video checkpoint supplied completion.
        return (details is self._episode._details and completed == self._episode._episode
                and self._cancelled() is False and self.retained())

    def local(self, rows):
        """As in saved Video Next, no local batch may replay the completed file."""
        choices = _group('local', rows, self._successor, self._home._scope[1])
        return rows if all(path != self._evidence[1] for _, _, path in choices) else None
