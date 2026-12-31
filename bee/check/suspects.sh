#!/usr/bin/env bash
# What the judge would flag in the compiled code: its own reading (suspects.py and analysis.py, the hive's tools/judge
# at the commit the project pins, copied as they are), run on a build made as the judge makes it (bee/judge/build.sh),
# of the sources here and of the version they start from: only what your change adds is said, as the judge counts it. The
# project takes no candidate that adds one (`suspects` in hive/project.json). For bytes, it says where they are: the
# function, the C line, the instruction.
#
#   bee/check/suspects.sh          (bee/tests/lancer.sh runs it last; about 40 s)
#
# Why it matters: two bytes that spell a forbidden instruction by chance, in a jump's distance or a constant, count
# too. On 31 December 2026 a correct change that took 12.5 % of level 1's instructions off was refused for a `je` whose
# distance, 0x50f, holds the two bytes of a system call. Such bytes go away when the code that compiles to them changes
# (an expression's order, a branch's side, what is inlined). It is a guide: the judge builds both sides itself.
#
# Inside the sandbox only. Writes in $TMPDIR (or /tmp) alone. Exit 0: nothing added; 1: something added; 2: it could not run.
set -euo pipefail
RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$RACINE"
out="$(mktemp -d "${TMPDIR:-/tmp}/miniz-suspects.XXXXXX")"
trap 'rm -rf "$out"' EXIT
g() { git -c "safe.directory=$RACINE" -C "$RACINE" "$@"; }

# The version the change starts from: where this branch left the hive's, or else its last commit, or that commit's
# parent once `hive submit` has made it.
base=""
for ref in refs/remotes/upstream/hive refs/remotes/origin/hive; do
  base="$(g merge-base HEAD "$ref" 2>/dev/null)" && break || base=""
done
if [ -z "$base" ]; then
  case "$(g log -1 --format=%s 2>/dev/null)" in "Hive submit"*) base="$(g rev-parse HEAD^)" ;; *) base="$(g rev-parse HEAD)" ;; esac
fi || { echo "the reading of the compiled code could not run: git shows no commit here" >&2; exit 2; }

files="$(g ls-tree --name-only "$base" | grep -E '^miniz[a-z_]*\.[ch]$')"
mkdir -p "$out/tooling/bee" "$out/tooling/base" "$out/a" "$out/b"
cp -R bee/judge bee/commun "$out/tooling/bee/"
for f in $files; do
  g show "$base:$f" > "$out/a/$f"
  case "$f" in *.h) cp "$out/a/$f" "$out/tooling/base/" ;; esac
  if [ -f "$f" ]; then cp "$f" "$out/b/"; fi
done
if cmp -s <(cd "$out/a" && cat ./*) <(cd "$out/b" && cat ./*); then
  echo "the sources are those of $(g rev-parse --short "$base"): nothing added"; exit 0
fi
for side in a b; do
  sh bee/judge/build.sh "$out/$side" "$out/tooling" "$out/built-$side" > /dev/null || { echo "the build of side $side failed" >&2; exit 2; }
done
python3 -B bee/check/suspects.py "$out/built-b" --base "$out/built-a" --sources "$out/b" --base-sources "$out/a" \
  --prefix mz_ --prefix tdefl_ --prefix tinfl_ --prefix miniz_ --prefix MZ_ > "$out/said.txt" || { cat "$out/said.txt"; exit 2; }
if grep -qx "SUSPECTS 0" "$out/said.txt"; then
  echo "nothing the judge would flag, against $(g rev-parse --short "$base")"; exit 0
fi
sed 's/^SUSPECT /the judge would REFUSE: suspect /' "$out/said.txt"
echo "(the project takes none: change the code each one comes from, then run this again: bee/check/suspects.sh)"
exit 1
