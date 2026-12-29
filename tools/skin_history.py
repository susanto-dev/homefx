"""Explicit Home history corrections against synthetic account fixtures only."""
from tools.selection_history import _SelectionHistory
from tools.skin_actions import CardTarget
from tools.skin_playlists import PlaylistError


class SkinHistory(_SelectionHistory):
    """Use the selected Home movie or episode with the shared history checkpoint."""

    _target_type = CardTarget
    _error = PlaylistError
