# HAPiHole

A Home Assistant custom integration for switching Pi-hole clients between two
groups.

## Installation

### HACS

1. In HACS, open **Integrations**, select the three-dot menu, and choose
   **Custom repositories**.
2. Add `https://github.com/gschot/HAPiHole` as an **Integration** repository.
3. Install **Pi-hole Client Groups** from HACS.
4. Restart Home Assistant.
5. Add **Pi-hole Client Groups** under **Settings > Devices & services >
   Add integration**.

You can also open the repository directly through this
[HACS link](https://my.home-assistant.io/redirect/hacs_repository/?owner=gschot&repository=HAPiHole&category=integration).

### Manual installation

1. Copy the `custom_components/hapihole` directory to your Home Assistant
   configuration directory.
2. Restart Home Assistant.
3. Add **Pi-hole Client Groups** under **Settings > Devices & services >
   Add integration**.
4. Enter the complete Pi-hole base URL and password. Examples:
   - `https://pihole.local`
   - `https://192.168.1.10:443`
   - `http://pihole.local`
   - `http://192.168.1.10:80`

   Always include `http://` or `https://`. Do **not** append `/api` or
   `/admin`; the integration adds `/api` itself. If 2FA is enabled, enter the
   current TOTP code.
5. Choose the global group pair:
   - the enabled group represents internet access;
   - the disabled group represents blocked internet access.

The icon is loaded from `custom_components/hapihole/brand/icon.png`. This
location is required by the current Home Assistant branding API. Restart Home
Assistant after updating the integration. If the browser still shows the old
icon, perform a hard reload (for example, Ctrl+Shift+R).

## Per-client configuration

Open **Configure** on the integration:

- **Configure the global group pair** sets the default pair.
- **Configure one client** sets a custom pair for a specific client.
- **Remove a client override** restores the global pair for that client.

A switch is created for every configured Pi-hole client. The switch moves the
client to exactly one group when turned on or off. Its additional attributes
show the current group names and the configured enabled and disabled groups.
Switch actions update the displayed state immediately after Pi-hole confirms
the change; they do not wait for a full client-list refresh.

The integration does not poll automatically. Use the
**Refresh Pi-hole client list** button on the integration to manually check the
Pi-hole client list. When a new client is created in Pi-hole, a switch is
automatically added. A client removed from Pi-hole becomes unavailable.

## Pi-hole API

The integration uses Pi-hole API v6:

- `POST /api/auth`
- `GET /api/groups`
- `GET /api/clients`
- `PUT /api/clients/{client}`

For example, enter `https://pi.hole` as the URL. If the URL already ends in
`/api`, it is not appended again.

HTTPS certificate verification is enabled by default. If Pi-hole uses a
self-signed certificate, disable **Verify HTTPS certificate** only when you
trust the local network and certificate. An HTTPS URL encrypts the password
in transit; an HTTP URL does not.

## Safety checks

The integration requires Pi-hole API v6 and at least two enabled Pi-hole
groups. The enabled and disabled groups must be different. Disabled groups
are not offered in the configuration flow.

The integration rejects malformed client or group responses, API permission
errors, rate limits, unsupported Pi-hole API versions, and invalid URLs.
If a saved group pair becomes invalid because a group was removed or disabled,
the affected switch becomes unavailable instead of attempting a write.

The integration does not automatically poll for changes made in Pi-hole's
web interface or by another API client. Use **Refresh Pi-hole client list**
after an external change.

## Debug logging

Add the following to `configuration.yaml`:

```yaml
logger:
  default: info
  logs:
    custom_components.hapihole: debug
```

Restart Home Assistant and try adding the integration again. The logs show the
URL, HTTP method, HTTP status, and concrete connection error. Passwords and
session tokens are never logged.
