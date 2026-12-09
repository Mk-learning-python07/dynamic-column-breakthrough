#!/usr/bin/env python3
import argparse
import hashlib
import os
import sys

DEFAULT_DIR = "dist"
SKIP_SUFFIX = (".txt", ".md", ".log")
SKIP_DIRS = {"logs", "__pycache__", "github"}


def sha256(path, chunk=1 << 20):
    """SHA-256 of a file, read in chunks.

    Inputs:
        path  : str - file path
        chunk : int - read size [bytes]
    Outputs:
        digest : str - hex digest
    """
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def collect(root):
    """List files under root to hash, skipping SKIP_DIRS, SKIP_SUFFIX and SHA256SUMS.

    Inputs:
        root : str - build directory
    Outputs:
        files : list[(str, str)] - sorted (posix relative path, full path)
    """
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in sorted(filenames):
            if name.endswith(SKIP_SUFFIX) or name == "SHA256SUMS":
                continue
            full = os.path.join(dirpath, name)
            out.append((os.path.relpath(full, root).replace(os.sep, "/"), full))
    return sorted(out)


def main():
    """Write SHA256SUMS for the build directory, or verify it with --check.

    Inputs:
        none - reads sys.argv
    Outputs:
        code : int - 0 if written or all match, 1 otherwise
    """
    ap = argparse.ArgumentParser(
        description="SHA-256 for every built file, in the format sha256sum -c understands.")
    ap.add_argument("directory", nargs="?", default=DEFAULT_DIR)
    ap.add_argument("--check", action="store_true",
                    help="verify against an existing SHA256SUMS instead of writing one")
    args = ap.parse_args()

    root = os.path.abspath(args.directory)
    if not os.path.isdir(root):
        print(f"{args.directory}/ does not exist -- build first.")
        return 1
    sums_path = os.path.join(root, "SHA256SUMS")

    if args.check:
        if not os.path.isfile(sums_path):
            print(f"No SHA256SUMS in {args.directory}/.")
            return 1
        bad = missing = 0
        for line in open(sums_path, encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            want, name = line.split(None, 1)
            name = name.lstrip("*")
            full = os.path.join(root, name)
            if not os.path.isfile(full):
                print(f"  MISSING  {name}")
                missing += 1
                continue
            got = sha256(full)
            print(f"  {'OK      ' if got == want else 'MISMATCH'} {name}")
            bad += got != want
        print(f"\n{bad} mismatch(es), {missing} missing.")
        return 1 if (bad or missing) else 0

    files = collect(root)
    if not files:
        print(f"Nothing to hash in {args.directory}/.")
        return 1
    lines = []
    print(f"{args.directory}/")
    for rel, full in files:
        digest = sha256(full)
        size = os.path.getsize(full)
        lines.append(f"{digest}  {rel}")
        print(f"  {digest}  {size / 1024 / 1024:8.1f} MB  {rel}")
    with open(sums_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"\nWrote {sums_path}")
    print("Publish it next to the downloads. To verify a download:")
    print("  macOS / Linux :  shasum -a 256 -c SHA256SUMS")
    print("  Windows       :  certutil -hashfile <file> SHA256")
    return 0


if __name__ == "__main__":
    sys.exit(main())
