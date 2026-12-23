# Caddy security baseline

A conservative Caddy reverse-proxy baseline for managed RHEL-family web hosts.
It complements the nginx baseline; it does not replace an existing edge or
change a live host. Configuration and examples are client-neutral. Keep real
domains, identity-provider policy, group IDs, allowlists, credentials and
deployment evidence in the private operational record.

The renderer creates a **new private candidate directory only**. It does not
download packages, install configuration, open a firewall, issue certificates,
change DNS, enable Fail2ban, or reload a service. The default candidate denies
all application requests. Treat an existing deployment as a migration with
explicit acceptance and recovery, not as a file-copy exercise.

## Supported scope and version policy

- Caddy **2.11.7 minimum**, standard modules, reviewed October 6, 2026. This is
  the tested floor, not a permanent assertion that a build is current or safe.
  Check [upstream releases](https://github.com/caddyserver/caddy/releases) and
  [security advisories](https://github.com/caddyserver/caddy/security/advisories)
  at every deployment and upgrade. Versions before 2.11.5 are affected by the
  [auth/application connection-selection advisory](https://github.com/caddyserver/caddy/security/advisories/GHSA-6365-7ppr-5r92).
- The reference service targets systemd **249+** on EL9/EL10. Both platforms
  require disposable-host lifecycle and SELinux acceptance before claiming
  deployment support. The portable suite is not that acceptance evidence.
- Direct client connections or destination NAT that **preserves source IPs**.
  A CDN, load balancer, source NAT, PROXY protocol or another reverse proxy
  needs a separate trust/enforcement review. The renderer deliberately offers
  no blanket `private_ranges` or arbitrary trusted-proxy option.
- A dedicated unprivileged `caddy` account, loopback HTTP application/auth
  endpoints, and one explicit DNS hostname. Remote backends need a separately
  reviewed TLS/mTLS profile with certificate validation; never add
  `tls_insecure_skip_verify` to make a connection work.
- HTTP/1.1 and HTTP/2 by default. HTTP/3 is explicit with `--http3`, plus a
  reviewed UDP 443 allowance and QUIC acceptance. No external Caddy plugin is
  needed by this baseline.

## Render a candidate

Run as an ordinary user in a trusted workspace. The output must not exist,
its parent must exist, and no path component may be a symlink. On macOS use
the real `/private/tmp` path instead of `/tmp`; examples below target Linux.
The output directory is `0700` and its files are `0600` regardless of umask.

```sh
# Safe starting point: HTTPS is configured, but every app request is denied.
caddy/render --output /var/tmp/caddy-deny --site portal.example.com

# An existing dedicated auth service makes the access decision.
caddy/render --output /var/tmp/caddy-auth --site portal.example.com \
  --mode forward-auth --upstream 127.0.0.1:8080 \
  --auth-upstream 127.0.0.1:4180 --auth-uri /verify

# Only when the application itself enforces authentication and authorization.
caddy/render --output /var/tmp/caddy-app --site portal.example.com \
  --mode application-auth --application-auth-reviewed \
  --upstream 127.0.0.1:8080 --max-body 1048576
```

`Caddyfile` is the candidate config; `caddy.service` is a complete reference
unit; `check-version` is its startup version gate; `PROFILE.json` records its
inputs and that no activation occurred. Rendering and the gate require Python 3.
The acknowledgement flag records an operator decision; it cannot verify the
application's authorization. Candidate files are private deployment artifacts
and must not be committed back to this repository.

| Mode | Authentication boundary |
| --- | --- |
| `deny` (default) | Returns 403, with no application upstream configured. |
| `forward-auth` | Auth service must return 2xx and a nonempty `X-Auth-Request-User`. Every other result, including an unavailable service or missing identity, stops access. |
| `application-auth` | Passes browser cookies/Authorization to the application; the application owns all access decisions. Requires the explicit review flag. |

The auth profile is a verification contract, **not a complete OIDC/OAuth
login implementation**. The verifier receives the original method and URI
on a GET subrequest; the application retains the original method and body.
Only authenticated user/email headers are copied. Incoming identity and
forwarding headers, including underscore aliases, are removed before auth.
Browser Cookie/Authorization are stripped before the application hop in this
profile, while remaining available to the verifier. The backend must accept
only this edge's traffic; local processes are also part of the host trust
boundary.

Any additional identity headers consumed by an application must be explicitly
stripped or replaced before use; this baseline cannot infer a custom header
contract. A backend that authorizes from a different untrusted header still
has an authorization vulnerability.

Configure exact login/callback/sign-out paths, group authorization, token
audience/issuer/nonce, PKCE, MFA, cookie attributes, expiry and CSRF protection
in the private identity integration. Do not exempt an entire `/oauth2/*` tree
or expose the verifier endpoint. Do not derive group requirements from user
query parameters. The generic `forward_auth` snippet does not relay refreshed
Set-Cookie headers on successful verification: a gateway requiring that must
use a reviewed expanded `reverse_proxy` response handler and cookie tests.
Neither status 200 nor successful MFA proves application object-level access.

## Security controls and their limits

| Area | Baseline decision |
| --- | --- |
| Admin API | Unix socket under `/run/caddy` mode 0700, no TCP admin listener; reload names that socket explicitly. Root and the Caddy identity remain privileged. |
| Configuration | Root-owned config; `persist_config off`; service starts from the reviewed file without `--resume`. No API credentials embedded in configuration. |
| TLS | Automatic HTTPS, stock supported TLS defaults, explicit hostname, strict SNI/Host agreement. No on-demand issuance or wildcard site. |
| HSTS | One year for this host only. No inherited subdomains or preload commitment. Establish working trusted HTTPS before activation; rollback cannot erase browsers' cached HSTS. |
| Requests | 32 KiB headers, 1 MiB body by default, 10-second header / 60-second body / two-minute idle bounds. Review uploads, streaming and long reports before changing limits. |
| Upstream | Three-second connection deadline, 60-second application response-header deadline and 64 KiB response-header cap; auth has tighter deadlines. No automatic retry policy for non-idempotent writes. |
| Browser | No-store, nosniff, DENY framing, no-referrer, restricted device permissions, conservative CSP fallback. An application-supplied CSP takes precedence and requires its own review. |
| Identity | Direct peers only; supplied forwarding/identity headers are removed. Auth profile permits only verifier-derived user/email; empty user fails closed. |
| Logs | JSON to journald; remove full URI (including path/query), all request/response headers and user ID from access and runtime request records. Keep peer IP, host, method, timing and status. |
| Service | Non-root, restrictive filesystem and process isolation, `0077` mask, bind-service capability only, protected runtime/state, bounded memory/tasks/restarts, no core limit allowance. |

Body limits are applied as the body is consumed; they do not promise to buffer
and validate an entire upload before any bytes reach the backend. Applications
must reject incomplete/oversized payloads before committing work. The backend
also needs timeouts, concurrency limits and query limits. Header/time bounds
and Fail2ban are not a substitute for upstream DDoS protection or application
rate limits. Standard Caddy has no nginx-style `limit_req` directive; third-party
rate-limit modules require a separate maintenance and supply-chain decision.

Compression is absent for these potentially sensitive dynamic responses; the
upstream transport does not add gzip negotiation. A backend can still compress
its own response, so review that behavior too. Add reviewed static caching and
compression only for non-secret content. Do not broadly add CSP `unsafe-inline`,
permissive CORS, a filesystem root or file browsing to resolve an app problem.

Log filtering does not guarantee that arbitrary modules, startup diagnostics,
or upstream errors cannot put secrets into a free-form message. Do not enable
debug, tracing, `log_credentials` or body logging in production. Test canaries
through success, denial and failure paths for the exact deployed build. Peer
IPs and hostnames are still sensitive operational data; set restricted access,
bounded persistent retention, off-host transport and an owner. Dropped journal
events invalidate assumptions made by a log-driven ban policy.

## Host integration and deployment

Use a signed, maintained package source appropriate to the target OS. Check
the actual executable version and modules, not just the RPM NEVRA. An older
RPM plus a newer versioned override is a separately maintained deployment:
updates to the RPM do not update that running binary. Review upstream
[installation](https://caddyserver.com/docs/install) and
[asset-signature verification](https://caddyserver.com/docs/signature-verification)
guidance. Pin reviewed artifacts, verify provenance/digests, and retain the
previous approved binary. Never `curl | sh` or run an unreviewed custom build.

Before adoption, save the existing unit, drop-ins, Caddyfile and exact binary
identity in a root-only recovery directory, including ACLs and SELinux labels.
Protect ACME account and certificate storage separately; it contains private
keys. Do not replace an existing unit wholesale without reconciling its package
paths, capabilities, dependencies and private overrides. The reference assumes
`/usr/bin/caddy`; adjust the version gate, start and reload together when using
a reviewed versioned executable. The gate rejects pre-2.11.7, prerelease,
development and unreviewed major versions; it does not check current advisory
feeds or prove build provenance. A root-owned executable must not be replaceable by the
service user through a writable parent, ACL or symlink target.

For a new approved deployment, establish a locked system `caddy:caddy` account
and `/etc/caddy` owned `root:caddy` mode `0750`. Promote the Caddyfile as
`root:caddy` mode `0640` and the unit as `root:root` mode `0644`. The unit creates
`/run/caddy` and `/var/lib/caddy` as service-owned `0700` directories. Existing
state may require a separately reviewed ownership/ACL migration; directory
creation settings alone do not prove all old files are private. The state and
runtime trees must be real directories, not links into other services' data.
Install the rendered `check-version` as
`/usr/local/libexec/config-caddy/check-version`, `root:root` mode `0755`, with
root-owned non-writable parent directories. The service refuses to start if
this gate is absent or rejects its selected binary. Python 3 must be in the
system service's trusted PATH.

Validate using the selected binary **as the service identity** with matching
XDG paths and access to the intended state directory. `caddy validate` provisions
modules and may touch local state; it is not an entirely side-effect-free audit.
Prefer `caddy adapt` for an offline syntax/structure inspection. Validation is
required before activation but does not prove running state, certificate
renewal, backend access, SELinux policy or application correctness.

```sh
# Review adaptation locally; full adapted config can contain private values.
/usr/bin/caddy adapt --config /var/tmp/caddy-auth/Caddyfile --adapter caddyfile

# After approved file promotion and directory preparation:
sudo -u caddy env XDG_DATA_HOME=/var/lib/caddy XDG_CONFIG_HOME=/var/lib/caddy/.config \
  /usr/bin/caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
sudo systemd-analyze verify /etc/systemd/system/caddy.service
```

Keep SELinux **Enforcing**. Restore distribution labels, inspect the effective
process domain and relevant AVCs, and resolve only the intended access. An
unconfined service is not evidence of effective MAC confinement. Package policy
may differ between OS releases; record it. Do not reuse nginx-specific policy,
turn off enforcement, grant broad network access or generate an `audit2allow`
module to get an acceptance check to pass.

Keep management separate using the reviewed [Tailscale](../tailscale/README.md)
or [OpenSSH](../ssh/README.md) model. Caddy does not justify changing the SSH port
or opening management services. Allow TCP 80/443 for direct automatic HTTPS;
allow UDP 443 only for the selected HTTP/3 profile. Never expose TCP 2019,
auth/backend ports or a generic public UDP 41641 exception. The existing nginx
firewalld service includes UDP 443, so it is not an exact h1/h2 Caddy allowlist.
Review both IPv4 and IPv6, provider/router rules, runtime/permanent zones and
Tailscale's own chains; do not reload/replace a firewall blindly. Confirm no
unneeded zone forwarding is enabled on a dedicated non-router host.

Reload configuration through the private socket only after validation. A unit
change requires `daemon-reload` and a controlled restart, followed by effective
process checks. Preserve working management access and a recoverable prior
configuration. If a reload fails, confirm the previous config still serves;
do not equate a command exit code with successful rollback. Roll back only
the approved files/binary, never restore old cookie secrets or replace live
ACME storage to undo a configuration change. Do not downgrade to a vulnerable
build as normal recovery policy.

## Acceptance and operations

Run `tests/caddy` for renderer boundaries. Run
`tests/caddy --caddy-bin /absolute/path/to/caddy` for isolated TLS tests using
synthetic auth/application servers. They use loopback ports, disposable
certificates and temporary storage; they do not issue public certificates or
test real IdP policy. See [acceptance.md](acceptance.md) for the required target
host checks, including restart/reboot, TLS renewal and negative authorization.

The service is a resource-bounded starting point, not a load-tested capacity
promise. Test large reports/uploads and bursts before accepting the memory,
task and timeout settings. Require independent availability/TLS-expiry alerts,
off-host protected backups with restore tests, vendor update ownership and
secret rotation. [Monit](../monit/README.md) can supply local observations;
prove alert receipt and recovery separately. Local logs and systemd restart
policies do not provide independent monitoring.

## Is Fail2ban useful?

Sometimes, as a secondary abuse control. It is **off by default** here. It does
not fix an auth bypass, inspect encrypted packets, protect an upstream link
from saturation, or add application authorization. See
[fail2ban.md](fail2ban.md) for topology, trustworthy signals, exclusions and
acceptance requirements. There is intentionally no active generic Caddy jail.

## Primary references

- [Caddy global options and administration](https://caddyserver.com/docs/caddyfile/options)
- [Caddy reverse proxy and client-address trust](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy)
- [Caddy forward authentication](https://caddyserver.com/docs/caddyfile/directives/forward_auth)
- [Caddy request body limits](https://caddyserver.com/docs/caddyfile/directives/request_body)
- [Caddy filtered logging](https://caddyserver.com/docs/caddyfile/directives/log)
- [Caddy service operations](https://caddyserver.com/docs/running)
- [systemd execution controls](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html)
