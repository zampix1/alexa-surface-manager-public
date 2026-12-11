# Pull request

## Summary

<!-- What does this change and why? -->

## Type of change

- [ ] Documentation
- [ ] Tests
- [ ] CI / packaging
- [ ] Bug fix (no behavior contract change)
- [ ] Behavior change (requires maintainer discussion first)

## Contract checklist

- [ ] Service count remains **60** and no service is renamed
- [ ] The internal integration domain (`alexa_surface_manager`) is unchanged
- [ ] Config-entry data/options contract is unchanged
- [ ] Mutating flows keep the dry-run → review → `execute` model with confirmation where required
- [ ] No private data introduced (hostnames, IPs, tokens, real device/room
      names, account identifiers) — the portability contracts must stay green
- [ ] `python -m unittest discover -s custom_components/alexa_surface_manager/tests` green
- [ ] `python -m unittest discover -s tests` green (portability, privacy,
      release package)

## Notes for the reviewer

<!-- Anything that needs context: audit findings, related issues, follow-ups. -->
