"""Manual list changes from synthetic saved Video widgets or directories."""
from tools.selection_lists import _SelectionLists
from tools.widget_target import WidgetTarget


class WidgetLists(_SelectionLists):
    """Use independent owned-list reads and a recording sink for a movie or whole show.

    An episode never substitutes for its whole show. The saved list supplies
    the selection only and cannot grant edit access to any destination.
    """

    _target_type = WidgetTarget
    _kinds = ('movie', 'show')
