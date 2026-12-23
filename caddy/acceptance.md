# Caddy deployment acceptance

Record results in the private deployment record, including exact Caddy binary
hash/version/modules, package identity, baseline revision, OS/systemd/kernel,
topology and approver. A checked-in checklist describes requirements; it is
not evidence that a host passed them. Run disruptive lifecycle/failure tests
on a disposable host or in an authorized maintenance window.

## Configuration and process

- Adapt and validate with the actual selected executable and service identity.
  Confirm no stale override, extra import, `--resume`, third-party module or
  environment substitution changes the reviewed candidate.
- Inspect `systemctl cat caddy` privately and `systemctl show caddy` for
  `User`, `Group`, `MainPID`, `ExecStart`, `ExecReload`, `DropInPaths`, `UMask`,
  `NoNewPrivileges`, `ProtectSystem`, `ProtectHome`, `CapabilityBoundingSet`,
  `RestrictAddressFamilies`, directory modes, memory/tasks and restart limits.
- Compare `/proc/PID/exe` with the approved binary and inspect `/proc/PID/status`
  for the actual UID/GID, `Umask: 0077`, `NoNewPrivs: 1` and capabilities.
  Check all process threads/children if extensions introduce them. Loaded unit
  values alone do not prove the running process adopted a changed restriction.
- Check ownership, modes, link counts, parent directories and extended ACLs
  on binary, config, runtime, state, socket, backups and private keys. Prove an
  unrelated user cannot read private state or access the admin socket. Confirm
  no 2019 TCP listener; check listeners by process on IPv4 and IPv6.
- Confirm SELinux Enforcing, intended confined domain and correct labels;
  inspect relevant AVCs with `ausearch --input-logs`. Do not publish raw logs.
  Exercise certificate write/renewal and backend/auth connections under policy.
- Review the host's actual core-dump collector/storage policy. `LimitCORE=0`
  alone may not stop a piped kernel core handler from storing a dump.
- On a disposable target, prove restart, reload, failed validation preserving
  old service, recovery, reboot persistence and certificate renewal. Confirm
  a unit weakening is detected by the review/check process. macOS socket tests
  do not exercise systemd or SELinux.

## Network, TLS and authentication

- Verify authoritative DNS, trusted HTTPS certificate, renewal/expiry monitoring,
  HTTP redirect/ACME behavior, supported TLS and hostname/SNI rejection. Test
  HTTP/2 separately; test HTTP/3 and UDP policy only if selected. The local
  Python TLS fixture currently exercises HTTP/1.1, not h2 or QUIC.
- Check the complete host/provider/router firewall in both runtime and
  persistent state. Public exposure must match TCP 80/443 and optional UDP
  443; backend/auth/admin remain inaccessible. Confirm selected management
  works from a fresh connection and public management attempts fail.
- For `forward-auth`, prove anonymous denial, wrong-group denial, authorized
  access, missing identity, auth timeout/refusal/5xx, missing/invalid cookies,
  spoofed canonical and alternate identity headers, and required cookie refresh.
  Inspect backend hit counts: denials must not reach the application.
- Test the deployed normalized/encoded/trailing-slash paths, login exemptions,
  GET/HEAD/POST/OPTIONS, original POST body, redirects, WebSockets if used, and
  representative exports/uploads. Never weaken authorization to obtain a
  successful health check. Do not expose private application diagnostics.
- Test one byte below, at and above upload bounds, with Content-Length and
  chunked/streaming inputs, long headers and slow clients. Backends must avoid
  committing partial requests. Capacity/load/streaming behavior is host/app
  acceptance, not proven by static limits.
- Check response headers on successes, redirects, auth denials, limit errors
  and backend outages. Parser-level errors before routing may use built-in
  responses; do not claim every such response receives site headers.
- Use synthetic canaries in Authorization, Cookie, response headers, query,
  path and body; verify access and runtime logs after success and failure.
  Review upstream logs independently. Prove retained logs exist, access is
  restricted, retention is bounded and off-host alert delivery is received.

## Operations and recovery

- Assign update/advisory and IdP secret/session-policy owners. Test a patched
  binary in the same auth topology before replacing the running executable.
- Back up configuration plus protected ACME/account state off-host. Prove a
  restore, preserve secret/session revocation, and document recovery ownership.
- Verify independent availability and TLS-expiry alerts with controlled
  failure/recovery receipt. A running local agent is not receipt proof.
- If Fail2ban is selected, complete every [jail acceptance requirement](fail2ban.md)
  and retain its observations and ban/unban evidence. Otherwise record it as
  deliberately not enabled rather than claiming intrusion banning exists.
