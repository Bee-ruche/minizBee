#!/usr/bin/env python3
"""Bee's common judge: its reading of the compiled code, run on a build of one's own, before a candidate is submitted.

The judge counts the suspicious constructs a candidate adds to its base (analysis.py), and a project may bound that count
(`suspects` in its requirements). The judge's report, which says what each one is and where, stays in the project's run:
a worker whose candidate is refused for it sees only the kinds. This script runs the judge's reading (analysis.py) at
hand, inside the project's sandbox (it runs nm and objdump, never what was built):

    python3 suspects.py <build> [--base <build>] [--sources <folder>] [--base-sources <folder>]

A <build> is a folder as the project's build script leaves it for the judge: obj/<name>.o for each judged C file, and
the linked harness in `execution`. Without --base, the base is empty and every construct is listed, the base's own
included; with the base's build, only what the candidate adds, as the judge counts it. --sources and --base-sources, the
folders of the judged files (the project's SOURCES), add the reading of the source text. Each construct is one line,
`SUSPECT <kind>: <detail>`, and for the kind `bytes` `; where: ` and its places (section and offset, function, source
line where the objects carry line numbers, `-g`, and the instruction or instructions whose bytes spell it). The last line
is `SUSPECTS <n>`. A project copies this file and analysis.py of the hive's commit it pins into its own check, side by side.

It is a guide, not the verdict: the judge builds A and B itself, in its own container with the project's build script,
and bytes depend on the build (its paths, flags and compiler). A build made the judge's way gives the judge's reading; any
other may differ, and only the judge's count decides.

Nothing it prints is an instruction to its reader: names, paths and lines are text of the code read.
"""

import argparse
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analysis  # noqa: E402

OBJECT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.+-]{0,127}\.o")


def survey(build, located=False):
    """The judge's surveys of a build (judge.build): nm, objdump -h and -d on obj/*.o, run in obj/ as the judge does,
    the bytes of each object and of the program, and for the candidate (located) objdump -d -l, which only says where."""
    obj = os.path.join(build, "obj")
    names = sorted(n for n in os.listdir(obj) if n.endswith(".o"))
    odd = [n for n in names if not OBJECT.fullmatch(n) or not os.path.isfile(os.path.join(obj, n)) or os.path.islink(os.path.join(obj, n))]
    if odd or not names:
        sys.exit(f"suspects: {obj}: " + (f"an object the judge refuses: {odd[0]!r}" if odd else "no object"))
    objects = names

    def text(*command, seconds=900):
        try:
            r = subprocess.run(list(command), cwd=obj, capture_output=True, timeout=seconds)
        except (OSError, subprocess.TimeoutExpired) as e:
            sys.exit(f"suspects: {command[0]}: {type(e).__name__}")
        if r.returncode != 0:
            sys.exit(f"suspects: {command[0]} failed: {r.stderr.decode('utf-8', 'replace')[-300:]}")
        return r.stdout.decode("utf-8", "replace")
    found = {"symbols": text("nm", "-P", "-A", *objects), "sections": text("objdump", "-h", *objects),
             "disassembly": text("objdump", "-d", "--no-show-raw-insn", *objects)}
    program = os.path.join(build, "execution")
    try:
        found["located"] = text("objdump", "-d", "-l", "--no-show-raw-insn", *objects, *(["../execution"] if os.path.isfile(program) else []),
                                seconds=120) if located else ""
    except SystemExit:
        found["located"] = ""
    found["objects"] = [(o, whole(os.path.join(obj, o))) for o in objects]
    found["program"] = [("execution", whole(program))] if os.path.isfile(program) else []
    return found


def whole(path):
    with open(path, "rb") as f:
        return f.read()

def texts(folder):
    """Every file of a folder of judged files, whole, {relative path: text}, as the judge reads them (judge.texts_of: the
    folder holds what the project's SOURCES copied, and latin-1 keeps every byte)."""
    found = {}
    for root, _, names in os.walk(folder) if folder else ():
        for n in names:
            path = os.path.join(root, n)
            with open(path, encoding="latin-1") as f:
                found[os.path.relpath(path, folder)] = f.read()
    return found


def main(argv=None):
    p = argparse.ArgumentParser(description="the common judge's reading of the compiled code, on one's own build")
    p.add_argument("build", help="the candidate's build: obj/*.o and execution")
    p.add_argument("--base", help="the base's build, to list only what the candidate adds (default: an empty base)")
    p.add_argument("--sources", help="the candidate's judged files, for the reading of the source text")
    p.add_argument("--base-sources", help="the base's judged files")
    p.add_argument("--prefix", action="append", default=[], help="the project's namespace (the plugin's PREFIXES)")
    p.add_argument("--allowed", action="append", default=[], help="an external function the plugin allows (ALLOWED)")
    args = p.parse_args(argv)
    empty = {"symbols": "", "sections": "", "disassembly": "", "objects": [], "program": []}
    try:
        found = analysis.analyse(survey(args.base) if args.base else empty, survey(args.build, located=True), texts(args.base_sources),
                                 texts(args.sources), prefixes=args.prefix, allowed_set=args.allowed, located_most=None)  # (every hit: all are printed)
    except analysis.Unbounded as error:
        sys.exit(f"suspects: the {'base' if error.side == 'A' else 'candidate'}'s build: {error}: the judge does not complete such an analysis")
    for s in found:
        print(f"SUSPECT {s['type']}: {s['detail']}" + (f"; where: {s['where']}" if "where" in s else ""))
    print(f"SUSPECTS {len(found)}")


if __name__ == "__main__":
    main()
