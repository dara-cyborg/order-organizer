class DomainError(Exception):
    """Base class for expected domain-level failures."""


class NoOrderFound(DomainError):
    """No order matched the requested message."""


class AlreadyPaid(DomainError):
    """An operation was attempted on an order that is already paid."""


class InvalidAmount(DomainError):
    """A monetary input is not a valid non-negative USD amount."""


class PrepaidExceedsTotal(DomainError):
    """A prepaid amount is greater than the order total."""


class NotAuthorized(DomainError):
    """The actor is not authorized to perform the requested operation."""


class InvalidDate(DomainError):
    """A report date is not valid."""


class PublishError(DomainError):
    """A Telegram publication or deletion failed."""
