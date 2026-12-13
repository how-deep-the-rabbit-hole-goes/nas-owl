# Security policy

## Supported versions

| Component | Supported |
|---|---|
| Integration `nas_owl`, latest release | yes |
| NAS app `nas_owl`, latest release | yes |
| Older releases | no; please update first |

Fixes are released as new versions of the integration and, if needed, of the NAS app.

## Reporting a vulnerability

Please do not open a public issue, discussion or pull request for a security problem. Use GitHub's
[private vulnerability reporting](https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/security/advisories/new) instead.

Helpful details:

- the affected component and version (integration, card or NAS app; Home Assistant version; NAS model and firmware),
- what an attacker needs (for example: a device in the local network, a Home Assistant user account),
- steps to reproduce and the impact you see.

What happens next:

- You get a first answer within 14 days. If not, please add a reminder to the advisory.
- The problem is confirmed or explained, a fix is prepared in private and released as a new version.
- The advisory is published after the release. You are credited unless you prefer not to be.

There is no bug bounty.

## Scope

In scope: the Home Assistant integration in `custom_components/nas_owl` (including the card), the NAS app in `nas-app/`
and the scripts in `tools/`.

Out of scope, please report to the respective project: WD firmware and WD's web server, SMART Sniffer and its agent,
Home Assistant itself. Also out of scope are attacks that already require root on the NAS or administrator rights in
Home Assistant.

## How NAS Owl handles security

- **Read only, local only.** The integration reads `/nas_owl/status.json` from the web server of the NAS in the local network.
  It stores no NAS login, uses no SSH and talks to no cloud service.
- **Untrusted input.** Requests time out after 10 s, do not follow redirects and stop at 256 KiB. `status.json` is validated
  (schema version, structure, value types) before it is used, and the card escapes every value before rendering it.
- **Setup input.** The address must be a host name or an IP address; URLs, paths, ports in the host field and user names are
  rejected. Notify targets must be existing notify services or scripts.
- **HTTPS is optional.** With HTTPS (WD's web server, port 8543) every request checks the certificate: against public CAs
  and the expected certificate name, a pinned SHA-256 fingerprint or your own CA; a failed check stops reading and raises a
  repair issue. Without HTTPS, `status.json` comes over plain HTTP and a device in the local network could pretend to be the
  NAS; NAS Owl only shows the data and never acts on the NAS.
- **What the file shows.** Anyone in the local network can read `status.json` without login: the RAID, volume and disk state,
  disk models, a hash and the last 4 characters of the disk serial numbers, but no IP addresses, user names or full serial
  numbers.
- **NAS app.** WD runs every app with full rights. The NAS Owl app only reads `/proc` and `/sys`, writes to RAM while running and
  writes to the data volume only for its device ID and when you save its settings. It opens no port of its own; WD's web
  server serves the file.
- **Settings on the NAS app page.** Saving goes through `settings.php`, which the app links only below `/apps/nas_owl/`. WD's
  web server serves that path only to browsers logged in to the dashboard. The script does not rely on a PHP login check and
  refuses every other path itself. It accepts only POST with the header `X-NAS-Owl: 1` and, where the browser sends it,
  `Sec-Fetch-Site: same-origin`, against requests from other web pages. It takes exactly three values from fixed lists and
  passes them to the app's shell script on standard input, never on a command line; the shell script checks them again.
  Should WD's web server ever serve `/apps/` without login, someone in the local network could change these three settings,
  nothing else.
- **Optional SMART Sniffer agent.** Its port 9099 answers in the local network without a password unless a token is set in its
  `config.yaml`.
- **Releases.** Every release lists the SHA-256 checksum of the NAS app package. Compare it before installing the `.bin`.
