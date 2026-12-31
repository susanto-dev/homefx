"""Private crash barrier for one profile's synthetic reporting sink."""
from tools.private_checkpoint import PrivateCheckpoint


# Acquire the history lock first on both paths. HistoryRestart holds it
# through its readback and any manual submission. A reporter releases
# both locks once its own durable pending marker excludes corrections.
HISTORY_FILE = 'simulated-history.json'


def _stamp(path):
    info = path.lstat()
    return info.st_dev, info.st_ino, info.st_ctime_ns


class _ReportRevision:
    """Track only the two replacements made by one delivery under its lock."""

    def __init__(self, reporter, origin, original):
        self._reporter, self._origin = reporter, origin
        self._original = self._current = original
        self._phase = 'idle'

    def __reduce__(self):
        raise TypeError('private_report_revision')

    def current(self, reporter):
        return (self._reporter is reporter and self._phase != 'closed'
                and self._current == _stamp(reporter._path))

    def matches(self, reporter, phase):
        return self._phase == phase and self.current(reporter)

    def retains(self, origin, path, original, current):
        return (self._origin is origin and self._reporter._path == path
                and self._original == original and self._current == current)

    def close(self):
        self._phase, self._origin = 'closed', None


class ReportingRestart(PrivateCheckpoint):
    """Bind to the recorder's original account and generation before dispatch.

    Supply a local, non-pumping identity probe. Use the same private directory
    across restarts. A pending marker cannot establish whether the sink acted.
    No observation or retry payload is stored and no timeout clears the marker.
    """

    def __init__(self, profile, current):
        super().__init__(profile, 'simulated-reporting.json', current)
        self._owner = self._identity()

    def _state(self, identity, row):
        if identity != self._owner:
            return 'stale'
        if row == ['v1']:
            return 'idle'
        if (type(row) is not list or len(row) != 4 or row[:2] != ['v1', 'pending']
                or type(row[2]) is not str or type(row[3]) is not int):
            return 'unavailable'
        return 'pending' if tuple(row[2:]) == identity else 'stale'

    def matches(self, account, generation):
        """Require the exact synthetic profile even if two accounts share a generation."""
        return self.owns(generation) and self._owner == self._checkpoint_identity(account, generation)

    def owns(self, generation):
        """Local identity check only, suitable for a final recorder guard."""
        return (self._owner is not None and type(generation) is int
                and self._owner[1] == generation and self._identity() == self._owner)

    def _with_history_lock(self, action):
        def if_idle(_, row):
            # A missing, malformed or pending history journal cannot
            # authorize a stop, even for another title in this profile.
            return self._transaction(action) if row == ['v1'] else 'pending'

        history = PrivateCheckpoint(self._path.parent, HISTORY_FILE, self._current)
        return history._transaction(if_idle)

    def recovery(self):
        """Fresh status for both journals, including before a Next offer."""
        return self._with_history_lock(self._state)

    def _deliver(self, generation, ready, record, owned, *, revision=None):
        # An idle journal that changed before our reservation proves the
        # observation was never submitted. A lost pending marker is ambiguous.
        changed = object()

        def replace(row, before, after):
            if revision is not None and (type(revision) is not _ReportRevision
                                         or not revision.matches(self, before)):
                return changed
            self._save(row)
            if revision is not None:
                revision._current = _stamp(self._path)
                revision._phase = after
            return True

        def reserve(identity, row):
            if self._state(identity, row) != 'idle' or identity[1] != generation:
                return False
            return replace(['v1', 'pending', *identity], 'idle', 'pending')

        def clear(identity, row):
            if self._state(identity, row) != 'pending':
                return False
            return replace(['v1'], 'pending', 'cleared')

        reserved = self._with_history_lock(reserve)
        if reserved is not True:
            return 'stale' if reserved is changed else 'pending'
        if not ready() or self._identity() != self._owner:
            # A queued callback superseded the sample before the sink ran.
            # Only the reserving owner may retire this provably unsent report.
            return 'stale' if self._transaction(clear) is True else 'pending'
        if record() is not True or not owned():
            return 'pending'
        return 'recorded' if self._transaction(clear) is True else 'pending'
