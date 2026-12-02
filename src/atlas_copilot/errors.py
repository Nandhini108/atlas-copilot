class AtlasError(Exception):
    """Base exception for Atlas Copilot."""


class RecoverableAtlasError(AtlasError):
    """An error a caller may recover from after changing input or state."""


class FatalAtlasError(AtlasError):
    """An error that prevents the current operation from continuing."""


class ModelValidationError(RecoverableAtlasError, ValueError):
    """A domain model was created with invalid data."""


class InvalidTicket(ModelValidationError):
    """A ticket contains invalid domain data."""


class InvalidDocument(ModelValidationError):
    """A document contains invalid domain data."""


class InvalidAnswer(ModelValidationError):
    """An answer contains invalid domain data."""


class InvalidAgentRun(ModelValidationError):
    """An agent run contains invalid domain data."""


class EntityNotFoundError(RecoverableAtlasError, LookupError):
    """A requested domain entity could not be found."""
