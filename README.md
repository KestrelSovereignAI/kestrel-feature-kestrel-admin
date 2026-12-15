# Kestrel Admin

Give one of your Kestrel agents the job of helping you set up and extend
Kestrel. Talk to it the way you would talk to a concierge. Start with what
you want your agents to do.

- “What could help my agent take notes on calls?”
- “Which of those features do I already have? Help me turn one on.”
- “Help me connect my project tracker. I only need to read tasks.”
- “There’s no connector for our inventory service. Help me design and build one.”

The role borrows the short, adaptable intake from Frinz’s original Emma
concierge. Kestrel’s original Emma is the genesis agent and development
orchestrator. She can also carry this role, and so can any other agent you
select. The package does not change the selected agent’s name or identity.

## Install and select the agent

Use Core with the admin feature and peer administration support. From that
Core environment, run `kestrel feature install kestrel-admin` to install
from GitHub and record the package in your host manifest.

For development from a local checkout, add this to
`.kestrel-host-features.toml` and run `kestrel feature sync`.

```toml
[[feature]]
name = "kestrel-admin"
editable = "/path/to/kestrel-feature-kestrel-admin"
```

In the host’s agent configuration, add `KestrelAdminFeature` to the selected
agent’s `features` list. Keep the other entries from its existing profile. If
it used the default profile, also list any optional features it should retain.
For example, this profile gives Emma model selection and the tools needed
for general feature management and MCP connectors when installed.

```toml
[agents.emma]
# Keep the existing agent settings, including data_dir.
features = [
  "KestrelAdminFeature", "BootstrapFeature", "ModelAgent",
  "FeatureFeaturesFeature", "MCPAgent",
]
```

Restart the selected agent and open its chat. Finish normal onboarding on a
new agent, or use `!skip-discovery` to start with its default personality.
Other agents that use the default profile or omit `KestrelAdminFeature` from
their list have no admin tools or concierge prompt. The role is independent
of the agent’s display name.

## What the concierge can do

| Request | How it works |
|---|---|
| Browse features | Search Core’s catalog and installed extension metadata. Check which features are installed, available, or active on the admin agent. |
| Configure Kestrel | Guide setup and use available model and feature tools for authorized changes. From sovereign chat, inspect another running local agent, load an installed feature, or update its non-secret settings. Review and approve the exact change in the existing chat approval dialog. |
| Connect a service | Use `MCPAgent` from `kestrel-feature-mcp` to find and connect existing MCP servers. |
| Build a feature or native connector | Use `FeatureFeaturesFeature` from `kestrel-feature-features` and its `WorkflowsFeature` integration for proposals, scaffolding, and governed workflow runs. Add both classes to the agent’s profile for this path. |
| Build a standalone MCP connector | Draft a scoped implementation brief. With a configured `TalonCoordinatorFeature` and user authorization, dispatch it to the user's chosen repository through Talon. Connect the reviewed server through MCP when it is ready. |

The concierge reports which integrations are active. Install and configure the
ones you need, then include them in the designated agent’s profile. The
conversation uses existing permissions and approvals. Enter secrets in the
operator’s credential or write-only configuration form.

For example, ask Emma “Load our inventory feature on Nellie and set its polling
interval to 30 seconds.” Emma checks Nellie’s feature state and requests approval for each
change she needs to apply. Each approval covers one agent and one operation.
The target can be busy or offline. Ask again when it is available. Features
that need web routes are scheduled for the target agent's next restart. Packages
must already be installed on the host.

To check setup without a model, send `!kestrel-admin-guide` in the selected
agent’s chat. `!kestrel-admin-catalog voice` searches for voice capabilities.

## Review tool permissions for another agent

Core 0.66.21 supports peer feature setup. Changing peer permissions requires
a newer build with the peer permission operation and named isolated tool
permissions. Install matching Core and Admin revisions together. In the
designated admin agent’s sovereign chat, name one running local agent and
one enabled feature. For example, ask Emma to let Claw use routine email with
global Auto off. Specify the email dispatcher, reading and sending. To use the
same flow without a model, run these commands in that chat.

```text
!admin-peer-features Claw EmailFeature
!admin-set-permissions Claw EmailFeature '{"email_feature":"auto","email_read":"auto","email_send":"auto"}'
```

Check the agent name and DID in the approval, then compare each current,
proposed and effective level. Approve once to save the listed changes together.
The approval is single-use. The settings persist across restarts. In this
example, inbox browsing and status retain their prior settings. Global Auto
also retains its prior setting. The send tool covers new messages as well as
replies, subject to the email channel’s existing rules.

Declining leaves the settings unchanged. If the agent or requested permissions
change during review, inspect them again and make a new proposal. Resolve any
temporary overrides first. You can verify the result in the target agent’s
Security Permissions panel and audit log. To undo a change, request a new batch
with the recorded previous levels.

## Development

Install into a venv synced from the Core checkout that contains the explicit
profile support. From the admin package checkout, run the following.

```bash
uv pip install --python /path/to/core/.venv/bin/python --no-deps -e .
/path/to/core/.venv/bin/python -m pytest -q
```

Before the first PyPI release, set the dependency floor to the first released
Core version that includes peer tool permission changes and test against its wheel.
