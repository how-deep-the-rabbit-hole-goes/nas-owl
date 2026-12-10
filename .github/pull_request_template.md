## What does this change?

<!-- One topic per pull request. Link the issue if there is one, e.g. "Fixes #12". -->

## How was it tested?

<!-- Commands you ran, NAS model and firmware, Home Assistant version. -->

## Checklist

- [ ] Tests added or updated for new behavior
- [ ] `ruff check .` and the tests pass (see [CONTRIBUTING.md](../CONTRIBUTING.md))
- [ ] User-facing texts are in both `translations/en.json` and `translations/de.json`
- [ ] The NAS app still writes only to RAM while running and never wakes sleeping disks
- [ ] No real serial numbers, MAC or IP addresses, host names or user names in tests or examples
- [ ] A line in [CHANGELOG.md](../CHANGELOG.md) under "Unreleased"
