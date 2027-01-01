"""One error class per reason a command stops."""

from __future__ import annotations


class KnowledgeError(Exception):
    """A command stopped. `field` and `suggestion` point at what to correct."""

    kind = "error"

    def __init__(self, message: str, field: str | None = None, suggestion: str | None = None) -> None:
        super().__init__(message)
        self.field = field
        self.suggestion = suggestion


class ConnectionFileError(KnowledgeError):
    kind = "connection"


class FetchError(KnowledgeError):
    kind = "fetch"


class WriteAccessError(KnowledgeError):
    kind = "write_access"


class ConfigurationError(KnowledgeError):
    kind = "configuration"


class ApprovalMismatchError(KnowledgeError):
    kind = "approval_mismatch"


class AmbiguousTargetError(KnowledgeError):
    kind = "ambiguous_target"


class ConflictError(KnowledgeError):
    kind = "conflict"


class DocumentError(KnowledgeError):
    kind = "document"


class ApprovedTextError(KnowledgeError):
    kind = "approved_text"


class NoSearchTermsError(KnowledgeError):
    """Neither a question nor a term was given. The command line reports it as a usage error."""

    kind = "usage"


class ClosedPublicationError(KnowledgeError):
    kind = "closed_publication"


class MissingExtraError(KnowledgeError):
    kind = "missing_extra"


class ModelUnavailableError(KnowledgeError):
    kind = "model_unavailable"


class IndexRefusedError(KnowledgeError):
    """An index built elsewhere cannot be used here. The message says why."""

    kind = "index_refused"


def error_text(error: KnowledgeError) -> str:
    """Return a stop as sentences: what is wrong, then the correction, when the message does not hold one."""
    if not error.suggestion or "Suggested correction" in str(error):
        return str(error)
    return f"{str(error).rstrip('.')}.\nSuggested correction: {error.suggestion.rstrip('.')}."
