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
