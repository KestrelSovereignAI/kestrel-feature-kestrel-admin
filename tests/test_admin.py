import asyncio
from importlib.metadata import entry_points
from types import SimpleNamespace

import pytest
from kestrel_sdk.tools.result import ToolResultStatus
from kestrel_sovereign.features import discover_features
from kestrel_sovereign.features.model.feature import ModelAgent
from kestrel_sovereign.features.security.permissions import PermissionStore

from kestrel_feature_kestrel_admin.feature import KestrelAdminFeature


def test_installed_admin_is_only_discovered_on_the_selected_profile():
    (entry,) = entry_points(
        group="kestrel_sovereign.features", name="KestrelAdminFeature"
    )
    assert entry.load() is KestrelAdminFeature

    agent = SimpleNamespace(_allowed_features={"KestrelAdminFeature"})
    selected = discover_features(agent, allowed_features=agent._allowed_features)
    admin = next(
        feature for feature in selected if feature.name == "KestrelAdminFeature"
    )
    asyncio.run(admin.initialize())
    (clause,) = admin.get_context_clause_registrations()
    assert clause.owner == admin.contribution_owner
    assert "kestrel_admin_guide" in clause.renderer()
    assert {tool.schema.command_prefix for tool in admin.get_tools()} == {
        "!kestrel-admin-catalog",
        "!kestrel-admin-guide",
        "!admin-peer-features",
        "!admin-load-feature",
        "!admin-configure-feature",
        "!admin-set-permissions",
    }

    ordinary = SimpleNamespace(_allowed_features=None)
    assert not any(
        isinstance(feature, KestrelAdminFeature)
        for feature in discover_features(ordinary)
    )
    with pytest.raises(
        RuntimeError, match="explicitly in this agent's feature profile"
    ):
        asyncio.run(KestrelAdminFeature(ordinary).initialize())


@pytest.fixture
def admin():
    agent = SimpleNamespace(_allowed_features={"KestrelAdminFeature"}, features={})
    feature = KestrelAdminFeature(agent)
    agent.features[feature.name] = feature
    return feature


def test_catalog_filters_current_agent_and_pages_without_repeats(admin):
    result = asyncio.run(
        admin.kestrel_admin_catalog("extension administration", "enabled")
    )
    assert result.status is ToolResultStatus.OK
    assert [row["id"] for row in result.data["features"]] == ["kestrel-admin"]

    result = asyncio.run(admin.kestrel_admin_catalog("mcp", "enabled"))
    assert result.data["features"] == []

    first = asyncio.run(admin.kestrel_admin_catalog())
    second = asyncio.run(admin.kestrel_admin_catalog(offset=first.data["next_offset"]))
    assert first.data["features"] and second.data["features"]
    assert not (
        {row["id"] for row in first.data["features"]}
        & {row["id"] for row in second.data["features"]}
    )
    assert (
        asyncio.run(admin.kestrel_admin_catalog(offset=-1)).status
        is ToolResultStatus.ERROR
    )


def test_guide_reports_only_tools_on_active_integrations(admin):
    model = ModelAgent(admin.agent)
    admin.agent.features[model.name] = model
    result = asyncio.run(admin.kestrel_admin_guide())
    assert result.data["integrations"]["ModelAgent"] == {
        "active": True,
        "dispatcher": model.tool_name,
        "available_tools": ["get_current_model", "list_models", "set_model"],
    }

    model.enabled = False
    result = asyncio.run(admin.kestrel_admin_guide())
    assert result.data["integrations"]["ModelAgent"] == {
        "active": False,
        "dispatcher": None,
        "available_tools": [],
    }
    result = asyncio.run(admin.kestrel_admin_guide("build"))
    assert (
        result.data["integrations"]["FeatureFeaturesFeature"]["available_tools"] == []
    )
    assert result.data["integrations"]["TalonCoordinatorFeature"]["active"] is False
    assert (
        asyncio.run(admin.kestrel_admin_guide("unknown")).status
        is ToolResultStatus.ERROR
    )


def test_permission_tool_proposes_changes_only_from_sovereign_chat(admin):
    name = "kestrel_admin_set_permissions"
    tools = {t.name: t for t in admin.get_tools()}
    assert name in tools
    assert admin.get_feature_permission_defaults().tool_overrides[name].value == "allow"
    guide = asyncio.run(admin.kestrel_admin_guide("features"))
    assert name in guide.confirmation
    for changes in ({}, None, ["email_send"]):
        refused = asyncio.run(
            admin.kestrel_admin_set_permissions("Claw", "EmailFeature", changes)
        )
        assert refused.status is ToolResultStatus.ERROR
    result = asyncio.run(
        admin.kestrel_admin_set_permissions(
            "Claw", "EmailFeature", {"email_read": "auto"}
        )
    )
    assert result.status is ToolResultStatus.ERROR
    if hasattr(PermissionStore, "preview_permission_changes"):
        assert "sovereign" in result.error.lower()
    else:
        assert "Update Kestrel Core" in result.error
        assert "No request was submitted" in result.error
