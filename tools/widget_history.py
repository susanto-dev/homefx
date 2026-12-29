"""Read and rehearse corrections for an explicit synthetic Video selection."""
from tools.selection_history import _SelectionHistory
from tools.widget_target import WidgetTarget


class WidgetHistory(_SelectionHistory):
    """Bind one guarded movie or episode. Never use a show ID for a viewing."""

    _target_type = WidgetTarget
    _error = ValueError
