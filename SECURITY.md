# Security

Do not put credentials, tokens, private history, or full Kodi backups into public
issues. For a suspected vulnerability, use GitHub private vulnerability reporting
if it is available. If unavailable, ask the maintainer for a private contact route
without disclosing exploit details or account data publicly.

No private reporting channel has been configured or verified by this project yet.

HomeFX Preview uses synthetic data and has no account login. The separately
installed [Development Video](docs/development-video.md) lets invited users
authorize Trakt and browse personal data through read-only views. The
[Development Test program](docs/development-device-test.md) exercises Trakt
account setup in its own profile. Treat both Development profiles as private.
Real-Debrid and media playback remain inactive. See [security design](docs/security.md).

The experimental repository package 0.2.0 prepares installation and updates through
Pages after merge. Publication is separate from successful TV installation or service
activation. Release history, package hashes and independent repository checks guard
artifact consistency. Hashes alone do not establish publisher trust. Development
requirements use reviewed version/hash locks and external workflow Actions retain
immutable commit pins. See [tooling coverage](docs/tooling-licenses.md) for the Ruff
gate and the official Kodi checker's remaining limitations.
