"""Separate approval of an episode from the later choice of an offline source."""
from tools.native_next import next_identity


class NextOffer:
    """The recording session owns this decision and consumes it before selection."""

    def __init__(self, previous, identity, recheck):
        self.previous = previous
        self.identity = identity
        self._recheck = recheck

    def pick(self, picker, labels):
        if not self.previous._eligible('ended'):
            return -1
        choice = picker(labels)
        if type(choice) is not int or not 0 <= choice < len(labels):
            return -1
        # The picker may pump an account change or a watched-status update.
        if (not self.previous._eligible('ended')
                or next_identity(self.previous._identity, self._recheck(),
                                 self.previous._generation) != self.identity
                or not self.previous._eligible('ended')):
            return -1
        return choice
