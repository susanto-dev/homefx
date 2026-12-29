"""Explicit R2 list changes on synthetic Home cards. No provider or transport."""
from tools.selection_lists import _SelectionLists
from tools.skin_actions import CardTarget
from tools.skin_playlists import PlaylistError


class CardLists(_SelectionLists):
    """Bind a private restart journal to the selected movie or whole show.

    The current pin provides context only. An independent destination reader
    and fresh membership evidence determine what the user may change.
    read_lists(account, generation) returns fresh ListRefs. read_membership
    and record each receive the verified account and an exact ListChange.
    """

    _target_type = CardTarget
    _kinds = ('movie', 'show')
    _error = PlaylistError
