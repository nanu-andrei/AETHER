"""Typed domain and boundary exceptions for AETHER."""


class AetherError(Exception):
    """Base application exception carrying a stable machine error code."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 400,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retryable = retryable


class ConfigError(AetherError):
    def __init__(self, message: str, *, code: str = "configuration_error") -> None:
        super().__init__(code, message, status_code=422, retryable=False)


class StorageError(AetherError):
    def __init__(self, message: str, *, code: str = "storage_error") -> None:
        super().__init__(code, message, status_code=500, retryable=False)


class ConflictError(AetherError):
    def __init__(self, message: str, *, code: str = "conflict") -> None:
        super().__init__(code, message, status_code=409, retryable=False)


class NotFoundError(AetherError):
    def __init__(self, message: str, *, code: str = "not_found") -> None:
        super().__init__(code, message, status_code=404, retryable=False)


class SecurityBoundaryError(AetherError):
    def __init__(self, message: str, *, code: str = "security_violation") -> None:
        super().__init__(code, message, status_code=403, retryable=False)


class InvalidStateTransitionError(AetherError):
    def __init__(self, message: str, *, code: str = "invalid_state_transition") -> None:
        super().__init__(code, message, status_code=409, retryable=False)


class StaleApprovalError(AetherError):
    def __init__(
        self,
        message: str,
        *,
        current_target_hash: str | None = None,
        code: str = "stale_approval",
    ) -> None:
        super().__init__(code, message, status_code=409, retryable=False)
        self.current_target_hash = current_target_hash


class QuotaExhaustedError(AetherError):
    def __init__(
        self,
        message: str,
        *,
        retry_after_seconds: int | None = None,
        code: str = "quota_exhausted",
    ) -> None:
        super().__init__(code, message, status_code=429, retryable=True)
        self.retry_after_seconds = retry_after_seconds


class ExternalInferenceDisabledError(AetherError):
    def __init__(self, message: str = "External LLM inference is disabled") -> None:
        super().__init__("external_llm_disabled", message, status_code=503, retryable=False)


class ValidationError(AetherError):
    def __init__(self, message: str, *, code: str = "validation_error") -> None:
        super().__init__(code, message, status_code=422, retryable=False)
