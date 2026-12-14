# Privacy and security

Both versions do all their work on your computer. There are no accounts,
analytics or tracking, and no information about you or your simulations leaves
your machine.

## The web version

The [web version](https://mk-learning-python07.github.io/dynamic-column-breakthrough/) is a set of static files served by GitHub
Pages over HTTPS. Opening it downloads those files, so GitHub sees your IP
address, as with any website, and keeps it under its own privacy policy. Those file requests, all to GitHub Pages,
are the only requests the page makes. After that every calculation runs inside the
browser tab: there is no server behind the page, so your inputs, data files and
results have nowhere to be sent. Saved files are downloads to your computer; the
case library, theme and unit choices are kept in your browser's local storage; the list of
this session's runs is in the tab's session storage and is erased when the tab closes.
The page runs in the browser's sandbox: it reads only the files you pick, and it
has no update check.

## The desktop app

The desktop app runs a local backend bound exclusively to `127.0.0.1`, so it
cannot be reached from your network or the internet.

### The single optional network request

If, and only if, you enable update checks, the application asks
`api.github.com` once a week for the latest published version number, so that it
can tell you when a new release is available. The request carries no
identifier, account, usage data or simulation content. As with any web request,
GitHub can see the originating IP address; that record is held by GitHub, and
neither the application nor its author receives it. Update checks are off until
you opt in, your choice is remembered, and it can be changed at any time under
**Credits** (footer, or the **Case** menu).

**The application never downloads or executes code on its own.** When a new
version is available it shows a link, and the decision is yours. Software that
can silently replace its own executable is an attractive route for malware if a
publisher is ever compromised; this application cannot do so, even if the
release page itself were taken over.

Further detail is given in
[PRIVACY.md](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/blob/main/PRIVACY.md)
and
[SECURITY.md](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/blob/main/SECURITY.md);
the latter also covers Host-header validation against DNS rebinding, the
security headers set on every response, input range checking, and the escaping
of release notes.

## Source code

The complete source is published in the
[repository](https://github.com/Mk-learning-python07/dynamic-column-breakthrough)
under the MIT License: the Python and C engines, the web version, the interface,
the tests and the build scripts. The following can also be checked without
reading any code:

- **SHA-256 fingerprints** confirm that the file you received is exactly the
  file that was published.
- **`requirements-lock.txt`** records the
  exact library versions the Windows build was produced from.
- **Network behaviour** can be confirmed with any network monitor: the desktop
  app makes no connections at all unless update checks are enabled, and a single
  weekly request to `api.github.com` if they are.
