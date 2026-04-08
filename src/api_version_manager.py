"""
API versioning and backward compatibility manager.
Enforces versioning rules, validates breaking change detection,
and manages the API product lifecycle.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple


class ChangeType(Enum):
    BREAKING = "breaking"
    NON_BREAKING = "non_breaking"
    ADDITIVE = "additive"


class CompatibilityStatus(Enum):
    COMPATIBLE = "compatible"
    BREAKING = "breaking"
    DEPRECATED = "deprecated"


@dataclass
class APIVersion:
    major: int
    minor: int
    patch: int = 0

    def __str__(self) -> str:
        return f"v{self.major}.{self.minor}.{self.patch}"

    def is_backward_compatible_with(self, other: "APIVersion") -> bool:
        """Same major version = backward compatible."""
        return self.major == other.major

    def is_major_bump(self, other: "APIVersion") -> bool:
        return self.major > other.major

    @classmethod
    def parse(cls, version_str: str) -> "APIVersion":
        """Parse 'v1.2.3' or '1.2.3' format."""
        clean = version_str.lstrip("v")
        parts = clean.split(".")
        major = int(parts[0]) if len(parts) > 0 else 0
        minor = int(parts[1]) if len(parts) > 1 else 0
        patch = int(parts[2]) if len(parts) > 2 else 0
        return cls(major=major, minor=minor, patch=patch)


@dataclass
class APIEndpoint:
    path: str
    method: str          # GET, POST, PUT, DELETE, PATCH
    parameters: Set[str] = field(default_factory=set)   # required param names
    optional_params: Set[str] = field(default_factory=set)
    response_fields: Set[str] = field(default_factory=set)
    deprecated: bool = False

    @property
    def key(self) -> str:
        return f"{self.method.upper()} {self.path}"


@dataclass
class APISpec:
    name: str
    version: APIVersion
    endpoints: List[APIEndpoint] = field(default_factory=list)
    base_path: str = "/api"

    def get_endpoint(self, method: str, path: str) -> Optional[APIEndpoint]:
        key = f"{method.upper()} {path}"
        for ep in self.endpoints:
            if ep.key == key:
                return ep
        return None

    @property
    def endpoint_keys(self) -> Set[str]:
        return {ep.key for ep in self.endpoints}


@dataclass
class CompatibilityReport:
    old_version: APIVersion
    new_version: APIVersion
    status: CompatibilityStatus
    breaking_changes: List[str] = field(default_factory=list)
    additive_changes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def is_compatible(self) -> bool:
        return self.status == CompatibilityStatus.COMPATIBLE

    @property
    def requires_major_bump(self) -> bool:
        return len(self.breaking_changes) > 0


class APICompatibilityChecker:
    """
    Checks backward compatibility between two API spec versions.
    Identifies breaking changes (endpoint removed, required param added,
    response field removed) vs additive changes (new endpoint, optional param added).
    """

    def check(self, old_spec: APISpec, new_spec: APISpec) -> CompatibilityReport:
        breaking = []
        additive = []
        warnings = []

        # Check for removed endpoints (breaking)
        removed = old_spec.endpoint_keys - new_spec.endpoint_keys
        for key in removed:
            breaking.append(f"Endpoint removed: {key}")

        # Check for added endpoints (additive)
        added = new_spec.endpoint_keys - old_spec.endpoint_keys
        for key in added:
            additive.append(f"New endpoint: {key}")

        # Check existing endpoints for parameter changes
        for old_ep in old_spec.endpoints:
            new_ep = new_spec.get_endpoint(old_ep.method, old_ep.path)
            if new_ep is None:
                continue  # already captured as removed

            # New required params added = breaking
            new_required = new_ep.parameters - old_ep.parameters
            for param in new_required:
                breaking.append(f"{old_ep.key}: new required parameter '{param}'")

            # Required params removed = non-breaking (clients don't need to send them)
            removed_required = old_ep.parameters - new_ep.parameters
            for param in removed_required:
                additive.append(f"{old_ep.key}: required parameter '{param}' made optional or removed")

            # Response fields removed = breaking
            removed_fields = old_ep.response_fields - new_ep.response_fields
            for field_name in removed_fields:
                breaking.append(f"{old_ep.key}: response field '{field_name}' removed")

            # Response fields added = additive
            added_fields = new_ep.response_fields - old_ep.response_fields
            for field_name in added_fields:
                additive.append(f"{old_ep.key}: new response field '{field_name}'")

            # Endpoint newly deprecated
            if new_ep.deprecated and not old_ep.deprecated:
                warnings.append(f"{old_ep.key}: endpoint marked as deprecated")

        # Determine overall status
        if breaking:
            status = CompatibilityStatus.BREAKING
        else:
            status = CompatibilityStatus.COMPATIBLE

        return CompatibilityReport(
            old_version=old_spec.version,
            new_version=new_spec.version,
            status=status,
            breaking_changes=breaking,
            additive_changes=additive,
            warnings=warnings,
        )

    def recommended_version_bump(self, report: CompatibilityReport) -> APIVersion:
        """Return the minimum version bump required given the compatibility report."""
        old = report.old_version
        if report.breaking_changes:
            return APIVersion(major=old.major + 1, minor=0, patch=0)
        elif report.additive_changes:
            return APIVersion(major=old.major, minor=old.minor + 1, patch=0)
        else:
            return APIVersion(major=old.major, minor=old.minor, patch=old.patch + 1)
