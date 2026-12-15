# Pi-hole Client Groups for Home Assistant

Quickly allow or block internet access for individual Pi-hole clients from
Home Assistant.

This custom integration creates one Home Assistant switch for every configured
Pi-hole client. Each switch moves that client between two Pi-hole groups:

- **On**: the client is in the enabled group, which represents internet access.
- **Off**: the client is in the disabled group, which represents blocked
  internet access.

The integration supports a global group pair and optional per-client overrides.
It is designed for fast device control from dashboards, automations, scripts,
and Home Assistant voice assistants.

## What you can do

- Allow or block internet access for a specific device with one switch.
- Use a global enabled/disabled group pair for all clients.
- Configure a different pair for an individual client.
- Use switches in Home Assistant automations and dashboards.
- Refresh the Pi-hole client list manually when clients change.

## Requirements

- Home Assistant 2026.1 or newer.
- Pi-hole 6.0 or newer with API v6.
- At least two enabled Pi-hole groups.
- A Pi-hole application password.

The enabled and disabled groups must be different. A disabled Pi-hole group
cannot be selected as either side of the pair.

The integration requires API v6. Older Pi-hole releases that expose only the
legacy API cannot be used.

The integration does not support one-time TOTP codes. If Pi-hole has 2FA
enabled, create and use a Pi-hole application password. The application
password must be configured in Pi-hole and can be reused when the API session
expires.

## Create a Pi-hole application password

1. Open the Pi-hole web interface.
2. Create a new application password in Pi-hole's application password or API
   settings.
3. Configure the returned application-password hash in Pi-hole as
   `webserver.api.app_pwhash`.
4. Store the generated application password in a secure place. Pi-hole shows
   the password only once.
5. Enter this application password in Home Assistant.

Do not enter the regular Pi-hole password or a TOTP code. A TOTP code is
short-lived and cannot be used for automatic session recovery.

## Prepare the Pi-hole groups

The integration does not create Pi-hole groups or configure Pi-hole domains,
lists, or blocking rules. Create and configure the two groups in Pi-hole first.

In the Pi-hole web interface:

1. Open **Settings > Group management > Groups**.
2. Create one group for the enabled state and one group for the disabled state.
   The names can be anything you choose.
3. Ensure that both groups are enabled.
4. Configure the domains and lists that are assigned to those groups so that:
   - the enabled group has the desired internet access;
   - the disabled group has the desired blocking behavior.
5. Open **Settings > Group management > Clients**.
6. Create or select the client and assign it to one of the two groups.

The two groups must represent the intended behavior. The integration only
changes which of these two groups a client belongs to.

For example, a group named `Allowed` can represent the enabled state, while a
group named `Blocked` represents the disabled state. The actual allow/block
rules are defined by Pi-hole's domain and list configuration for those groups.

## Install with HACS

1. Open HACS and go to **Integrations**.
2. Open the three-dot menu and select **Custom repositories**.
3. Add `https://github.com/gschot/HAPiHole` as an **Integration**.
4. Install **Pi-hole Client Groups**.
5. Restart Home Assistant.
6. Go to **Settings > Devices & services**, select **Add integration**, and
   choose **Pi-hole Client Groups**.

You can also use the
[HACS repository link](https://my.home-assistant.io/redirect/hacs_repository/?owner=gschot&repository=HAPiHole&category=integration).

## Install manually

1. Copy the `custom_components/hapihole` directory to your Home Assistant
   `config` directory.
2. Restart Home Assistant.
3. Add **Pi-hole Client Groups** under **Settings > Devices & services**.

## Initial setup

Enter the complete Pi-hole base URL and the Pi-hole application password.

Examples:

- `https://pihole.local`
- `https://192.168.1.10:443`
- `http://pihole.local`
- `http://192.168.1.10:80`

Always include `http://` or `https://`. Do not append `/api` or `/admin`; the
integration adds `/api` automatically.

For HTTPS, certificate verification is enabled by default. Disable
**Verify HTTPS certificate** only when you intentionally use a trusted
self-signed certificate on a trusted local network.

After the connection is validated, select:

- **Enabled group**: the Pi-hole group that represents internet access.
- **Disabled group**: the Pi-hole group that represents blocked internet
  access.

## Reconfigure the connection

To change the Pi-hole URL, application password, or HTTPS certificate setting:

1. Open **Settings > Devices & services**.
2. Open the **Pi-hole Client Groups** integration.
3. Select the entry menu and choose **Reconfigure**.
4. Enter the complete Pi-hole URL and the new application password.
5. Submit the form.

The new connection is validated before the entry is updated. If validation
fails, the existing connection remains in use. Changing the URL also changes
the entry's unique identifier and title.

## Using the integration

### How a switch changes Pi-hole

When a switch is turned on or off, Home Assistant sends a Pi-hole client update
with exactly one group ID:

- On writes the enabled group ID.
- Off writes the disabled group ID.

This replaces the client's complete group membership list. The integration
does not preserve other group memberships. If the client currently belongs to
additional Pi-hole groups, those memberships are removed by the switch action.

To keep Home Assistant in control:

- Use two dedicated Pi-hole groups for this integration.
- Avoid assigning the same client to additional groups while the switch is in
  use.
- Do not change the client's groups in Pi-hole at the same time as Home
  Assistant.
- If you edit the client in Pi-hole, use **Refresh Pi-hole client list**
  afterwards.

### Switches

Every configured Pi-hole client gets one switch. The switch's state is:

- **On** when the client is in the enabled group.
- **Off** when the client is in the disabled group.
- **Unknown** when the client is in neither selected group or in both selected
  groups.

The switch attributes show the client identifier, current group IDs and names,
and the configured enabled and disabled group names.

### Global and per-client groups

Open **Configure** on the integration:

- **Configure the global group pair** changes the default pair.
- **Configure one client** creates an override for one client.
- **Remove a client override** restores the global pair for that client.

### Refreshing clients

The integration does not poll continuously. Use the
**Refresh Pi-hole client list** button to check for:

- newly configured Pi-hole clients;
- deleted Pi-hole clients;
- group membership changes made outside Home Assistant.

A newly discovered client gets a switch automatically. A client removed from
Pi-hole becomes unavailable.

## How external changes are handled

Pi-hole API v6 does not provide a WebSocket, SSE, webhook, or event stream for
client-group changes. The integration therefore:

- reads the client and group state during initial setup;
- reads the client and group state when **Refresh Pi-hole client list** is
  pressed;
- does not continuously poll for changes;
- does not receive automatic notifications when Pi-hole is changed elsewhere.

Changes made through Home Assistant are visible immediately after Pi-hole
confirms the write. Changes made in Pi-hole's web interface or by another API
client remain stale in Home Assistant until a manual refresh.

Pi-hole sessions expire after a period of inactivity. When a session expires,
the integration silently signs in again with the stored application password
and retries the original action. The user does not need to open a
reauthentication flow.

The integration does not support TOTP codes. It therefore cannot recover a
session that was created with the regular Pi-hole password when 2FA is enabled.

The following table shows the expected result:

| Change made outside Home Assistant | Result before refresh | Result after refresh |
| --- | --- | --- |
| Client moved to the enabled group | Old state remains visible | Switch becomes on |
| Client moved to the disabled group | Old state remains visible | Switch becomes off |
| Client moved to neither selected group | Old state remains visible | Switch becomes unknown |
| Client moved to both selected groups | Old state remains visible | Switch becomes unknown |
| Client deleted from Pi-hole | Old switch remains visible | Switch becomes unavailable |
| Configured group deleted or disabled | Old switch remains visible | Switch becomes unavailable |

An unknown state means that the client is not in exactly one of the two
configured groups. It is not a connection error.

The integration does not automatically re-add a client or recreate a deleted
group.

## Safety checks

The integration validates the connection and configuration before creating
entities. It also checks for:

- invalid or incomplete URLs;
- unsupported Pi-hole API versions;
- invalid credentials or expired sessions;
- API permission errors;
- API rate limits;
- malformed client or group responses;
- fewer than two enabled groups;
- identical enabled and disabled groups;
- disabled or removed configured groups;
- clients that no longer exist;
- request timeouts.

If a saved group pair becomes invalid, the affected switch becomes unavailable
instead of sending an unsafe write.

If the application password has changed or is no longer valid, automatic
session recovery cannot continue. Home Assistant will then ask for
reauthentication.

If a client is removed from Pi-hole, the switch becomes unavailable after the
next successful refresh. If the client is re-added later, a new switch is
created by the refresh.

## Troubleshooting

### "Unable to connect to Pi-hole"

- Confirm that the URL includes `http://` or `https://`.
- Do not add `/api` or `/admin`.
- Check that Home Assistant can reach the Pi-hole host and port.
- Use HTTPS for encrypted password transmission where possible.
- If Pi-hole uses a self-signed certificate, verify that the certificate is
  trusted before disabling certificate verification.
- Verify that you entered a Pi-hole application password, not the regular
  Pi-hole password or a TOTP code.

### "The Pi-hole application password is invalid"

- Verify that the application password is enabled and configured in Pi-hole.
- Verify that `webserver.api.app_pwhash` contains the hash returned by Pi-hole.
- Create a new application password if the existing one was removed or
  changed.
- Re-enter the application password in Home Assistant.

### A switch shows the wrong state

The state may have been changed in Pi-hole after the last refresh. Press
**Refresh Pi-hole client list** and check the client in Pi-hole.

If the switch becomes unknown, verify that the client belongs to exactly one
of the two selected groups.

### A switch is unavailable

- Refresh the client list.
- Verify that both configured groups still exist and are enabled.
- Verify that the client still exists in Pi-hole.
- Check the Home Assistant logs for a detailed error.

### "Pi-hole API v6 is not available"

The integration requires Pi-hole API v6. Upgrade Pi-hole or use the matching
API version before configuring the integration.

### Debug logging

Add the following to `configuration.yaml`:

```yaml
logger:
  default: info
  logs:
    custom_components.hapihole: debug
```

Restart Home Assistant and reproduce the issue. Logs include the URL, HTTP
method, HTTP status, and connection error. Passwords and session tokens are
never logged.

## Future ideas

The following features are possible future extensions:

- Link clients to schedules based on Home Assistant calendars or external
  calendars.
- Automatically allow or block internet access at configured times.
- Check whether Pi-hole clients are active.
- Use timers to show how long each client has been active per day, week, month,
  or other period.
- Add usage summaries and activity history for individual clients.

These ideas are not implemented yet.

## Keywords

Home Assistant, Pi-hole, HACS, custom integration, internet access control,
client blocking, device internet access, Pi-hole groups, parental controls,
network access control.
