#!/usr/bin/env bash
# Publishes the web version (dist-web/) to the gh-pages branch of the public repository, which GitHub Pages serves at
#   https://mk-learning-python07.github.io/dynamic-column-breakthrough/
#
#   bash publish-web.sh                     push dist-web/ as it is (build it first: python tools/build_web.py)
#   bash publish-web.sh --build             rebuild dist-web/ first (needs python with numpy; zig only if the .wasm is missing)
#   bash publish-web.sh web-site.tar.gz     push a packed site (made by tools/build_web.py --pack), e.g. from a Codespace
#   BT_WEB_MSG="..." bash publish-web.sh    custom commit message
#
# The branch holds the built site only. It is cloned into a temporary folder, so this repository
# never gets a remote. main (README, wiki, releases) is not touched. Safe to re-run: pushes only if something changed.
# First time only: GitHub -> Settings -> Pages -> Build and deployment -> Source "Deploy from a branch",
# Branch "gh-pages" / "(root)" -> Save.
set -euo pipefail
REPO="Mk-learning-python07/dynamic-column-breakthrough"
URL="https://mk-learning-python07.github.io/dynamic-column-breakthrough/"
REMOTE="${BT_WEB_REMOTE:-https://github.com/$REPO.git}"
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SITE="$HERE/dist-web"
command -v git >/dev/null 2>&1 || { echo "git is not installed."; exit 1; }

if [ -n "${1:-}" ] && [ "$1" != "--build" ]; then
  [ -f "$1" ] || { echo "$1: no such file"; exit 1; }
  UNPACK=$(mktemp -d "${TMPDIR:-/tmp}/bt-site.XXXXXX")
  tar -xzf "$1" -C "$UNPACK"
  SITE="$UNPACK"
  echo "==> site from $1"
fi
if [ "${1:-}" = "--build" ]; then
  PY=$(command -v python || command -v python3)
  echo "==> building dist-web/ with $PY"
  (cd "$HERE" && "$PY" tools/build_web.py)
fi
for f in index.html build.txt .nojekyll web/worker.js web/engine/bt_core.wasm; do
  [ -f "$SITE/$f" ] || { echo "site: $f is missing - run: python tools/build_web.py  (or bash publish-web.sh --build)"; exit 1; }
done
if find "$SITE" -type f \( -name '*.py' -o -name '*.c' -o -name '*.h' -o -name '*.sh' -o -name '*.map' \) | grep -q .; then
  echo "dist-web/ contains source files - refusing to publish:"; find "$SITE" -type f \( -name '*.py' -o -name '*.c' -o -name '*.h' -o -name '*.sh' -o -name '*.map' \); exit 1
fi
BUILD=$(cat "$SITE/build.txt")
echo "==> site: $SITE (build $BUILD, $(find "$SITE" -type f | wc -l | tr -d ' ') files)"

WORK=$(mktemp -d "${TMPDIR:-/tmp}/bt-pages.XXXXXX")
trap 'rm -rf "$WORK" ${UNPACK:+"$UNPACK"}' EXIT
echo "==> cloning $REPO (gh-pages)"
if git clone --quiet --depth 1 --branch gh-pages "$REMOTE" "$WORK/site" 2>/dev/null; then
  :
else
  echo "    no gh-pages branch yet - creating it"
  git clone --quiet --depth 1 "$REMOTE" "$WORK/site"
  git -C "$WORK/site" checkout --quiet --orphan gh-pages
fi
cd "$WORK/site"
git config core.autocrlf false
git config core.safecrlf false
git rm -r --quiet --cached . >/dev/null 2>&1 || true
find . -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
cp -R "$SITE"/. .
git add -A
if git diff --cached --quiet; then
  echo "==> nothing changed - the site already serves build $BUILD"
  echo "    $URL"
  exit 0
fi
git commit --quiet -m "${BT_WEB_MSG:-web version $BUILD}"
echo "==> pushing gh-pages"
git push --quiet origin gh-pages
echo
echo "Published build $BUILD. GitHub Pages updates in about a minute:"
echo "    $URL"
echo "First time only: Settings -> Pages -> Source 'Deploy from a branch', branch gh-pages / (root)."
