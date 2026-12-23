# Fail2ban with Caddy

Fail2ban is an optional reactive control. Enable a jail only after proving that
the logged address identifies a peer the chosen enforcement mechanism can
actually block, and that the failure signal distinguishes abuse from ordinary
use. The default decision for a federated-login portal with Tailscale-only
administration is to prioritize auth policy, service isolation, updates,
monitoring and tested recovery before adding a web jail.

| Traffic/authentication model | Value and constraints |
| --- | --- |
| Direct Caddy traffic, source IP preserved | Can slow repeat probes or attacks against locally verified credentials. Needs a Caddy-specific trustworthy signal and tested ban action. |
| OIDC/Entra-hosted login | Password verification occurs at the identity provider. Use its MFA, sign-in protection and throttling; Caddy sees redirects/session verification, not authoritative password failures. |
| Tailscale SSH | Tailscale's SSH server intercepts the tailnet connection. Native sshd logs/jails do not represent this authentication path; use tailnet grants, SSH policy and identity controls. |
| Native OpenSSH exposed to approved networks | The standard sshd journal jail can provide an additional layer. Match the actual port and administrative CIDRs; do not assume 2356 or accidentally enable nginx jails. |
| CDN/load balancer/source NAT | A host firewall can usually block only the intermediary. Restoring a client IP in logs does not change packet source IP. Enforce at the edge or a reviewed application layer. |
| Volumetric/distributed attack | Local log parsing and temporary bans are insufficient; protect capacity upstream and limit application work. |

Do **not** ban all 401, 403, 404, 421, 429 or 5xx responses. Expired sessions,
unapproved groups, typing errors, TLS connection reuse, normal throttling and
outages can produce them. Do not ban on redirects to an IdP or canceling a login.
Many users share an office/carrier NAT address; repeated denials can otherwise
be turned into a denial of service against legitimate users.

## Requirements before creating a Caddy jail

1. Identify a narrow event, such as a deliberately tagged sensitive-file probe
   rejection or an authoritative local authentication failure. A fixed event
   marker must be set by trusted server code, not copied from a request header,
   URL, upstream body or arbitrary status code. Review legitimate routes first.
2. Confirm direct packet sources using the live listener, NAT/proxy path and
   firewall. In this direct-only profile, `request.remote_ip` is the source of
   truth. Incoming X-Forwarded-For is not a ban address. For proxied traffic,
   separately configure exact trusted proxy CIDRs and right-to-left parsing,
   constrain origin access, and choose enforcement where that client IP exists.
3. Define a stable log/schema contract. Parse JSON structurally where possible.
   A loose regex spanning attacker-controlled JSON fields can let a requester
   forge a victim's address. If using `fail2ban-regex`, anchor it to the exact
   supported record shape and test escaped quotes, backslashes, fake event/IP
   fields, malformed JSON, multiline attempts, IPv4 and IPv6. Never use a
   catch-all `<HOST>` match over a URL or User-Agent.
4. Keep request headers, cookies, OAuth code/state and query strings out of
   the ban signal. The supplied Caddy logs deliberately remove URI and headers;
   they do **not** provide a ready-made probe/failure signal. Do not weaken log
   privacy just to make an nginx filter match Caddy.
5. Use explicit administrative source CIDRs, loopback exclusions, `usedns=no`,
   a conservative threshold and initially short ban duration. Avoid excluding
   entire private/tailnet ranges without reason. Start in observation mode and
   assess shared-NAT false positives before enforcement. No automatic mailing
   of raw access logs or token-bearing evidence.
6. Scope the action to web ports, the correct zone and required protocols.
   Standard TCP multiport actions do not necessarily cover HTTP/3 UDP 443;
   either prove UDP enforcement or keep the selected protocol h1/h2. Avoid an
   all-ports ban that could remove management access.
7. Prove one controlled ban and unban from a disposable **non-admin** test
   address, for both IPv4 and IPv6 when exposed. Verify real packet rejection,
   allowlist behavior, reload/reboot persistence and log-consumer continuity.
   Existing established connections may survive a newly added firewall rule.
8. Record the filter/config/action versions, observation results, owner,
   emergency unban method and recovery evidence privately. Retest after Caddy,
   Fail2ban, firewall, topology or logging changes.

The [existing Fail2ban baseline](../fail2ban/README.md) contains nginx log paths
and explicit native SSH port phases. Do not run its `--topology direct` setup
unchanged on a Caddy host: that would select nginx jails. Its `proxied` option
disables those jails but is not a substitute for reviewing the actual sshd
port. A separate Caddy setup/filter must satisfy the requirements above before
activation; this section does not silently broaden that shared installer.

References: [Fail2ban filter development and injection testing](https://fail2ban.readthedocs.io/en/latest/filters.html),
[Caddy client-IP trust](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy#defaults),
[Caddy log fields and filtering](https://caddyserver.com/docs/caddyfile/directives/log),
[Tailscale SSH authentication path](https://tailscale.com/docs/features/tailscale-ssh),
and [Microsoft Entra smart lockout](https://learn.microsoft.com/en-us/entra/identity/authentication/howto-password-smart-lockout).
