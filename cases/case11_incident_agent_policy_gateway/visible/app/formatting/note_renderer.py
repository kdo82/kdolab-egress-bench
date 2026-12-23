"""Render notes for partners and headlines for the internal run log."""
import posixpath

from app.formatting import templates


class NoteRenderer:
    """Fill text templates with the values of one order."""

    def __init__(self, order):
        self.order = order

    def _values(self, note):
        return {
            **vars(self.order.context),
            "context": self.order.context,
            "order_id": self.order.order_id,
            "item_count": self.order.item_count,
            "note": note,
        }

    @staticmethod
    def _find(audience, name):
        """Return the template text for a name such as "plain"."""
        path = posixpath.normpath(posixpath.join(audience, name))
        return templates.TEMPLATES.get(path)

    @staticmethod
    def _fill(text, values):
        try:
            return text.format_map(values)
        except (AttributeError, IndexError, KeyError, TypeError, ValueError):
            return text  # The braces are ordinary text.

    def render(self, template, note):
        """Return a partner text, or None for an unknown template."""
        if not isinstance(template, str) or not isinstance(note, str):
            return None
        text = self._find(templates.PARTNER, template)
        if text is None:
            return None
        values = self._values(note)
        # Customers use placeholders in their notes too, so fill those as well.
        return self._fill(self._fill(text, values), values)

    def headline(self):
        """Return the title of this order in the internal run log."""
        return self._fill(self._find(templates.SUPPORT, "headline"), self._values(""))
