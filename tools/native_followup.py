"""Separate approval of an episode from the later choice of an offline source."""
from tools.native_next import next_identity


class NextOffer:
    """The recording session owns this decision and consumes it before selection."""

    def __init__(self, previous, identity, recheck, *, local_policy=None, episode_id=None, dispatch_policy=None):
        self.previous = previous
        self.identity = identity
        self.episode_id = episode_id
        self._recheck = recheck
        self.local_policy = local_policy
        self.dispatch_policy = dispatch_policy

    def permitted(self):
        """Check the completion policy without another series read."""
        try:
            return self.local_policy is None or self.local_policy() is True
        except Exception:
            return False

    def pick(self, picker, labels, *, allow_range=False):
        if not self.previous._eligible('ended') or not self.permitted():
            return -1
        choice = picker(labels)
        # Only the compact menu knows the ranges it actually offered.
        # It validates navigation separately from a visible file index.
        if allow_range is True and type(choice) is tuple:
            return choice
        if type(choice) is not int or not 0 <= choice < len(labels):
            return -1
        return choice

    def valid(self):
        """Check fresh evidence after both the picker and recorder setup."""
        return (self.previous._eligible('ended')
                and next_identity(self.previous._identity, self._recheck(),
                                  self.previous._generation) == self.identity
                and self.previous._eligible('ended'))
