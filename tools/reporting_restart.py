"""Private crash barrier for one profile's synthetic reporting sink."""
from tools.private_checkpoint import PrivateCheckpoint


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

    def owns(self, generation):
        """Local identity check only, suitable for a final recorder guard."""
        return (self._owner is not None and type(generation) is int
                and self._owner[1] == generation and self._identity() == self._owner)

    def recovery(self):
        return self._transaction(self._state)

    def _deliver(self, generation, ready, record, owned):
        def reserve(identity, row):
            if self._state(identity, row) != 'idle' or identity[1] != generation:
                return False
            self._save(['v1', 'pending', *identity])
            return True

        def clear(identity, row):
            if self._state(identity, row) != 'pending':
                return False
            self._save(['v1'])
            return True

        # Release the profile lock before any recorder callback. Competing
        # reporters can only observe the marker, never take it over.
        if self._transaction(reserve) is not True:
            return 'pending'
        if not ready() or self._identity() != self._owner:
            # A queued callback superseded the sample before the sink ran.
            # Only the reserving owner may retire this provably unsent report.
            return 'stale' if self._transaction(clear) is True else 'pending'
        if record() is not True or not owned():
            return 'pending'
        return 'recorded' if self._transaction(clear) is True else 'pending'
