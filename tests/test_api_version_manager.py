"""
Tests for APICompatibilityChecker and APIVersion.
"""
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.api_version_manager import (
    APICompatibilityChecker,
    APIEndpoint,
    APISpec,
    APIVersion,
    CompatibilityStatus,
)


# ------------------------------------------------------------------ #
# Fixtures                                                             #
# ------------------------------------------------------------------ #

def make_v1():
    return APISpec(
        name="User API",
        version=APIVersion(1, 0),
        endpoints=[
            APIEndpoint(
                path="/users",
                method="GET",
                parameters=set(),
                response_fields={"user_id", "email", "status"},
            ),
            APIEndpoint(
                path="/users/{id}",
                method="GET",
                parameters={"id"},
                response_fields={"user_id", "email", "status", "created_at"},
            ),
            APIEndpoint(
                path="/users",
                method="POST",
                parameters={"email", "name"},
                response_fields={"user_id", "email"},
            ),
        ],
    )


# ------------------------------------------------------------------ #
# TestAPIVersion                                                       #
# ------------------------------------------------------------------ #

class TestAPIVersion:

    def test_str_representation(self):
        v = APIVersion(1, 2, 3)
        assert str(v) == "v1.2.3"

    def test_backward_compatible_same_major(self):
        v1 = APIVersion(1, 0)
        v2 = APIVersion(1, 5)
        assert v2.is_backward_compatible_with(v1) is True

    def test_not_backward_compatible_different_major(self):
        v1 = APIVersion(1, 0)
        v2 = APIVersion(2, 0)
        assert v2.is_backward_compatible_with(v1) is False

    def test_is_major_bump(self):
        v1 = APIVersion(1, 0)
        v2 = APIVersion(2, 0)
        assert v2.is_major_bump(v1) is True

    def test_not_major_bump_same_major(self):
        v1 = APIVersion(1, 0)
        v2 = APIVersion(1, 5)
        assert v2.is_major_bump(v1) is False

    def test_parse_with_v_prefix(self):
        v = APIVersion.parse("v2.3.1")
        assert v.major == 2
        assert v.minor == 3
        assert v.patch == 1

    def test_parse_without_v_prefix(self):
        v = APIVersion.parse("1.5.0")
        assert v.major == 1
        assert v.minor == 5

    def test_parse_major_only(self):
        v = APIVersion.parse("3")
        assert v.major == 3
        assert v.minor == 0


# ------------------------------------------------------------------ #
# TestCompatibleChanges                                                #
# ------------------------------------------------------------------ #

class TestCompatibleChanges:

    def setup_method(self):
        self.checker = APICompatibilityChecker()

    def test_identical_specs_are_compatible(self):
        v1 = make_v1()
        v2 = make_v1()
        v2.version = APIVersion(1, 1)
        report = self.checker.check(v1, v2)
        assert report.is_compatible is True
        assert len(report.breaking_changes) == 0

    def test_new_endpoint_is_additive(self):
        v1 = make_v1()
        v2 = make_v1()
        v2.version = APIVersion(1, 1)
        v2.endpoints.append(APIEndpoint(path="/users/{id}/preferences", method="GET"))
        report = self.checker.check(v1, v2)
        assert report.is_compatible is True
        assert any("preferences" in c for c in report.additive_changes)

    def test_new_optional_response_field_is_additive(self):
        v1 = make_v1()
        v2 = make_v1()
        v2.version = APIVersion(1, 1)
        v2.endpoints[0].response_fields = {"user_id", "email", "status", "metadata"}
        report = self.checker.check(v1, v2)
        assert report.is_compatible is True
        assert any("metadata" in c for c in report.additive_changes)


# ------------------------------------------------------------------ #
# TestBreakingChanges                                                  #
# ------------------------------------------------------------------ #

class TestBreakingChanges:

    def setup_method(self):
        self.checker = APICompatibilityChecker()

    def test_removed_endpoint_is_breaking(self):
        v1 = make_v1()
        v2 = make_v1()
        v2.version = APIVersion(2, 0)
        v2.endpoints = [ep for ep in v2.endpoints if ep.path != "/users/{id}"]
        report = self.checker.check(v1, v2)
        assert report.status == CompatibilityStatus.BREAKING
        assert any("/users/{id}" in c for c in report.breaking_changes)

    def test_new_required_parameter_is_breaking(self):
        v1 = make_v1()
        v2 = make_v1()
        v2.version = APIVersion(2, 0)
        v2.endpoints[2].parameters = {"email", "name", "tenant_id"}  # added tenant_id required
        report = self.checker.check(v1, v2)
        assert report.status == CompatibilityStatus.BREAKING
        assert any("tenant_id" in c for c in report.breaking_changes)

    def test_removed_response_field_is_breaking(self):
        v1 = make_v1()
        v2 = make_v1()
        v2.version = APIVersion(2, 0)
        v2.endpoints[1].response_fields = {"user_id", "email"}  # removed status and created_at
        report = self.checker.check(v1, v2)
        assert report.status == CompatibilityStatus.BREAKING

    def test_breaking_change_requires_major_bump(self):
        v1 = make_v1()
        v2 = make_v1()
        v2.version = APIVersion(1, 1)
        v2.endpoints = [ep for ep in v2.endpoints if ep.path != "/users"]
        report = self.checker.check(v1, v2)
        assert report.requires_major_bump is True

    def test_deprecated_endpoint_adds_warning(self):
        v1 = make_v1()
        v2 = make_v1()
        v2.version = APIVersion(1, 1)
        v2.endpoints[0].deprecated = True
        report = self.checker.check(v1, v2)
        assert len(report.warnings) > 0


# ------------------------------------------------------------------ #
# TestVersionBumpRecommendation                                        #
# ------------------------------------------------------------------ #

class TestVersionBumpRecommendation:

    def setup_method(self):
        self.checker = APICompatibilityChecker()

    def test_breaking_recommends_major_bump(self):
        v1 = make_v1()
        v2 = make_v1()
        v2.endpoints = []
        report = self.checker.check(v1, v2)
        rec = self.checker.recommended_version_bump(report)
        assert rec.major == 2
        assert rec.minor == 0

    def test_additive_recommends_minor_bump(self):
        v1 = make_v1()
        v2 = make_v1()
        v2.endpoints.append(APIEndpoint(path="/health", method="GET"))
        report = self.checker.check(v1, v2)
        rec = self.checker.recommended_version_bump(report)
        assert rec.major == 1
        assert rec.minor == 1

    def test_no_changes_recommends_patch_bump(self):
        v1 = make_v1()
        v2 = make_v1()
        report = self.checker.check(v1, v2)
        rec = self.checker.recommended_version_bump(report)
        assert rec.major == 1
        assert rec.minor == 0
        assert rec.patch == 1
