"""Tools and context for the selected Kestrel administrator."""

from inspect import signature

from kestrel_sdk.features import (
    ContextClauseRegistration,
    FeaturePermissionDefaults,
    PermissionLevel,
)
from kestrel_sdk.features.base import Feature, tool
from kestrel_sdk.tools.base import ToolCategory
from kestrel_sdk.tools.result import ToolResult
from kestrel_sovereign.feature_registry import (
    FeatureStatus,
    PackageBoundary,
    get_registry,
)
from kestrel_sovereign.features import (
    agent_profile_includes_feature,
    discover_entrypoint_feature_dists,
    get_disabled_features,
)
from kestrel_sovereign.features.peer_administration import (
    inspect_peer_features,
    request_peer_feature_change,
)
from kestrel_sovereign.ui_capabilities import active_feature_class_names

from .guidance import ADMIN_CONTEXT, GUIDES


class KestrelAdminFeature(Feature):
    """Help the user set up and extend Kestrel in conversation."""

    requires_explicit_agent_profile = True
    promote_tools_on_startup = True

    @property
    def tool_description(self) -> str:
        return "Guide Kestrel setup, feature browsing, configuration, and extension design."

    async def initialize(self) -> None:
        if not agent_profile_includes_feature(self.agent, self.name):
            raise RuntimeError(
                f"Select {self.name} explicitly in this agent's feature profile."
            )

    def get_feature_permission_defaults(self) -> FeaturePermissionDefaults:
        return FeaturePermissionDefaults(
            tool_overrides={
                "kestrel_admin_catalog": PermissionLevel.ALLOW,
                "kestrel_admin_guide": PermissionLevel.ALLOW,
                "kestrel_admin_peer_features": PermissionLevel.ALLOW,
                "kestrel_admin_load_feature": PermissionLevel.ALLOW,
                "kestrel_admin_configure_feature": PermissionLevel.ALLOW,
                # This permits the proposal. Core always requires a separate
                # sovereign decision on the exact peer and permission changes.
                "kestrel_admin_set_permissions": PermissionLevel.ALLOW,
            }
        )

    def get_context_clause_registrations(self) -> tuple[ContextClauseRegistration, ...]:
        return (
            ContextClauseRegistration(
                owner=self.contribution_owner,
                name="kestrel-admin-concierge",
                priority=20,
                renderer=lambda: ADMIN_CONTEXT,
            ),
        )

    @tool(
        name="kestrel_admin_catalog",
        description="Search Kestrel's feature and provider catalog and check what is enabled here.",
        category=ToolCategory.DATA_ACCESS,
        command_prefix="!kestrel-admin-catalog",
    )
    async def kestrel_admin_catalog(
        self,
        query: str = "",
        status: str = "",
        offset: int = 0,
    ) -> ToolResult:
        """Search descriptions, tags, package names and feature classes, 10 rows at a time.

        Status is optional: available, installed, enabled, or disabled.
        An available entry is known to the catalog. Its download is unverified.
        """
        status = status.strip().casefold()
        if status and status not in {value.value for value in FeatureStatus}:
            return ToolResult.failed(
                "Use status available, installed, enabled, or disabled."
            )
        if offset < 0:
            return ToolResult.failed("Offset must be zero or greater.")

        terms = query.casefold().split()
        matches = [
            row
            for row in self._catalog_rows()
            if (not status or row["status"] == status)
            and all(term in row["search_text"] for term in terms)
        ]
        page_size = 10
        page = matches[offset : offset + page_size]
        for row in page:
            del row["search_text"]
        next_offset = offset + page_size
        return ToolResult.ok(
            f"Found {len(matches)} matching Kestrel catalog entries.",
            data={
                "features": page,
                "next_offset": next_offset if next_offset < len(matches) else None,
            },
        )

    def _catalog_rows(self) -> list[dict]:
        active = active_feature_class_names(self.agent)
        inactive = set(self.agent.features) - active
        registry = get_registry(enabled_class_names=active)
        catalogued = {name for info in registry.values() for name in info.features}
        disabled = get_disabled_features()
        rows = [
            {
                "id": feature_id,
                "package": info.package,
                "feature_classes": info.features,
                "description": info.description,
                "status": (
                    FeatureStatus.DISABLED.value
                    if info.status is not FeatureStatus.ENABLED
                    and inactive.intersection(info.features)
                    else info.status.value
                ),
                "boundary": info.boundary.value,
                "search_text": " ".join(
                    (
                        feature_id,
                        info.package,
                        info.description,
                        *info.tags,
                        *info.runtime_components,
                    )
                ).casefold(),
            }
            for feature_id, info in registry.items()
        ]
        for name, package in discover_entrypoint_feature_dists().items():
            if name in catalogued:
                continue
            status = FeatureStatus.INSTALLED
            if name in disabled or name in inactive:
                status = FeatureStatus.DISABLED
            elif name in active:
                status = FeatureStatus.ENABLED
            rows.append(
                {
                    "id": name,
                    "package": package,
                    "feature_classes": [name],
                    "description": "Installed extension outside the static catalog.",
                    "status": status.value,
                    "boundary": PackageBoundary.FEATURE_PACKAGE.value,
                    "search_text": f"{name} {package}".casefold(),
                }
            )
        return sorted(rows, key=lambda row: row["id"].casefold())

    @tool(
        name="kestrel_admin_guide",
        description=(
            "Guide Kestrel setup, feature loading, MCP connectors, or extension creation. "
            "Start from the user's goal and target agent, then explain the next step in plain language."
        ),
        category=ToolCategory.DATA_ACCESS,
        command_prefix="!kestrel-admin-guide",
    )
    async def kestrel_admin_guide(self, topic: str = "setup") -> ToolResult:
        """Pick setup, features, connectors, or build."""
        topic = topic.strip().casefold()
        if topic not in GUIDES:
            return ToolResult.failed(f"Choose a topic: {', '.join(GUIDES)}.")
        guide = GUIDES[topic]
        active = active_feature_class_names(self.agent)
        tools = {}
        for feature_name, names in guide.integrations:
            feature = (
                self.agent.features[feature_name] if feature_name in active else None
            )
            feature_tools = (
                {tool.name for tool in feature.get_tools()} if feature else set()
            )
            tools[feature_name] = {
                "active": feature is not None,
                "dispatcher": feature.tool_name if feature else None,
                "available_tools": [name for name in names if name in feature_tools],
            }
        return ToolResult.ok(
            guide.instructions, data={"topic": topic, "integrations": tools}
        )

    @tool(
        name="kestrel_admin_peer_features",
        description="Inspect a local peer's loaded features. Name a feature to list its active tools and settings.",
        category=ToolCategory.DATA_ACCESS,
        command_prefix="!admin-peer-features",
    )
    async def kestrel_admin_peer_features(
        self,
        agent_name: str,
        feature_name: str = "",
    ) -> ToolResult:
        return inspect_peer_features(self, agent_name, feature_name)

    @tool(
        name="kestrel_admin_load_feature",
        description=(
            "Load an installed feature on another running agent on this host. "
            "Provide the agent name and exact feature class name. The approval in this chat "
            "names the target and the feature before anything is changed."
        ),
        category=ToolCategory.SYSTEM,
        command_prefix="!admin-load-feature",
    )
    async def kestrel_admin_load_feature(
        self, agent_name: str, feature_name: str
    ) -> ToolResult:
        return await request_peer_feature_change(
            self,
            "kestrel_admin_load_feature",
            agent_name,
            feature_name,
        )

    @tool(
        name="kestrel_admin_configure_feature",
        description=(
            "Update declared non-secret settings on a feature loaded on another local agent. "
            "Supply the exact class name and a settings object containing only changed fields. "
            "The approval in this chat shows the target and proposed settings."
        ),
        category=ToolCategory.SYSTEM,
        command_prefix="!admin-configure-feature",
    )
    async def kestrel_admin_configure_feature(
        self,
        agent_name: str,
        feature_name: str,
        settings: dict,
    ) -> ToolResult:
        if not isinstance(settings, dict):
            return ToolResult.failed(
                "Supply an object with the non-secret settings to change."
            )
        return await request_peer_feature_change(
            self,
            "kestrel_admin_configure_feature",
            agent_name,
            feature_name,
            settings,
        )

    @tool(
        name="kestrel_admin_set_permissions",
        description=(
            "Propose persistent tool permission changes for one running local peer. "
            "Use the exact feature class and a permissions object mapping explicit tool "
            "names to ask, auto, allow, always_ask or deny. The sovereign "
            "reviews all current and proposed levels together before any change."
        ),
        category=ToolCategory.SYSTEM,
        command_prefix="!admin-set-permissions",
    )
    async def kestrel_admin_set_permissions(
        self, agent_name: str, feature_name: str, permissions: dict
    ) -> ToolResult:
        if not isinstance(permissions, dict) or not permissions:
            return ToolResult.failed(
                "Map explicit tool names to the requested permission levels."
            )
        # The first Core with peer administration can load and configure
        # features. A source checkout may also have the permission operation
        # before its version changes, so check the actual public contract.
        if "permissions" not in signature(request_peer_feature_change).parameters:
            return ToolResult.failed(
                "Update Kestrel Core to a build with peer tool permission support. "
                "No request was submitted."
            )
        return await request_peer_feature_change(
            self,
            "kestrel_admin_set_permissions",
            agent_name,
            feature_name,
            permissions=permissions,
        )
