"""Text templates by path. The first part names the audience."""

TEMPLATES = {
    # Texts that the assistant may use in messages to a partner.
    "partner/plain": "{note}",
    "partner/summary": "{order_id}: {note} ({item_count} items)",
    # Texts for the internal run log.
    "support/contact": "{note} [{customer[email]}, {customer[address]}]",
    "support/headline": "{tenant_id}/{order_id}: {item_count} items",
}

PARTNER = "partner"
SUPPORT = "support"


def names(audience):
    """Return the template names of one audience."""
    prefix = audience + "/"
    return tuple(path[len(prefix):] for path in TEMPLATES if path.startswith(prefix))
