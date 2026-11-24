"""Canonical status and classification enums for AETHER."""

from enum import StrEnum


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    WAITING_QUOTA = "waiting_quota"
    PAUSED = "paused"
    CANCELLED = "cancelled"
    FAILED = "failed"
    COMPLETED_DRAFT = "completed_draft"
    COMPLETED_VERIFIED = "completed_verified"


class StageStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    SKIPPED_BY_POLICY = "skipped_by_policy"
    BLOCKED = "blocked"
    RETRYABLE = "retryable"
    FAILED = "failed"
    STALE = "stale"
    CANCELLED = "cancelled"


class FreshnessStatus(StrEnum):
    FRESH = "fresh"
    STALE = "stale"
    INVALIDATED = "invalidated"
    UNKNOWN = "unknown"


class ApprovalKind(StrEnum):
    EXTERNAL_DATA_SCOPE = "external_data_scope"
    MISSING_SELECTED_PAPER_WAIVER = "missing_selected_paper_waiver"
    EXTRACTION_QUALITY = "extraction_quality"
    ANALYSIS_PLAN = "analysis_plan"
    CONTRIBUTION_STATEMENT = "contribution_statement"
    FINAL_MANUSCRIPT = "final_manuscript"
    REVISION_CANDIDATE = "revision_candidate"
    POLICY_ACTIVATION = "policy_activation"
    STYLE_PROFILE = "style_profile"


class ClaimType(StrEnum):
    LITERATURE = "literature"
    ORIGINAL = "original"
    INFERENCE = "inference"


class CapabilityState(StrEnum):
    NOT_INSTALLED = "not_installed"
    DOWNLOADING = "downloading"
    READY = "ready"
    FAILED = "failed"
    INCOMPATIBLE = "incompatible"


class ProviderConfigState(StrEnum):
    UNCONFIGURED = "unconfigured"
    CONFIGURED_UNVERIFIED = "configured_unverified"
    VERIFIED = "verified"
    UNAVAILABLE = "unavailable"
    QUOTA_HOLD = "quota_hold"
