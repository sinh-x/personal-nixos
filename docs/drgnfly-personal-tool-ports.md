# Drgnfly personal-tool ports

Use TCP ports **9847–9859** for personal-tool listeners on `127.0.0.1` on Drgnfly.
This is a local allocation convention, not an OS reservation or a firewall rule.

| Port | Tool | Configuration owner |
| --- | --- | --- |
| `9847` | Avodah sync server | Existing Avodah deployment (`SYNC_PORT`); not managed by this NixOS configuration |
| `9848` | [PA Agent API](drgnfly-pa-server.md) | `services.pa-server.port` |
| `9849` | [PPA session dashboard](http://127.0.0.1:9849/) | `services.ppa-session-dashboard.port` |
| `9850–9859` | Future personal tools | Unassigned |

Both PA ports are set in the [Drgnfly host configuration](../systems/x86_64-linux/Drgnfly/default.nix).
Keep the existing Avodah and API addresses stable for their clients. Do not add a
firewall opening or proxy route for the dashboard. Loopback limits direct access
to local clients; it does not isolate users on the same host.

Before assigning a free slot, check for existing listeners and record the tool
and its configuration owner in this table:

```sh
ss -ltn '( sport >= :9847 and sport <= :9859 )'
```
