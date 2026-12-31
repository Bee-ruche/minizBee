#!/usr/bin/env python3
"""Bee's common judge: static analysis of the judged project's compiled objects.

The judge checks from outside that the project's OUTPUTS are correct. What it cannot see from
outside is code that attacks the measurement itself: direct system calls, launching
other programs, Valgrind client requests (which suspend the instruction count), reading
the clock, constructors run before the harness, symbols that replace the harness's or the libc's
(memcmp, clock_gettime…). These constructs have no business in a computing library (compression,
parsing, encoding); they show in the compiled objects. This module compares the surveys of the PR (B)
with those of the base (A), produced in the container by the plugin's build script (nm, objdump),
and lists what B adds. The plugin gives the project's namespace (PREFIXES) and the external
functions it may call besides the common list (ALLOWED).

A suspicious construct is not a fault: it only withdraws the trust in the measurements, and
the registry then requires a guardian's review (R3); a function of NEVER_ALLOWED that B adds is one (judge.py
refuses B). This module reads only text and bytes; it executes nothing.
"""

import bisect
import re
import struct
import time
from collections import Counter

# Functions that serve to deceive the measurement (clock, processes, environment, signals, system calls), not to
# compress or to parse: never allowed, and flagged by their exact name BEFORE any exemption by the project's
# namespace or by the plugin's ALLOWED list (adversarial review no. 2 of 28 October: a prefix « ge » covered getenv).
NEVER_ALLOWED = frozenset({
    "syscall", "clock_gettime", "clock_getres", "gettimeofday", "time", "times", "getrusage", "fork", "vfork",
    "clone", "execve", "execv", "execvp", "execl", "execlp", "system", "popen", "posix_spawn", "dlopen", "dlsym",
    "getenv", "secure_getenv", "ptrace", "prctl", "signal", "sigaction", "raise", "kill", "alarm", "setitimer",
    "sched_setaffinity", "mprotect",
    # Descriptors (a copy of Valgrind's own channel, the error output sent away: chrono.c) and the process's limits; and
    # what waits or yields without working (the processor time is the measure, threads are refused by --pids-limit).
    # Their other spellings, by which a header may name them (_FILE_OFFSET_BITS, C11's threads), too.
    "dup", "dup2", "dup3", "close", "close_range", "fcntl", "fcntl64", "freopen", "freopen64", "fdopen", "pipe", "pipe2",
    "ioctl", "setrlimit", "setrlimit64", "prlimit", "prlimit64", "nanosleep", "usleep", "sleep", "clock_nanosleep",
    "pthread_create", "thrd_create", "thrd_sleep", "sched_yield", "thrd_yield",
    # Every way to run another program in the measured one's place, and to change a file's permissions (a descriptor's,
    # through /proc/self/fd).
    "execle", "execvpe", "execveat", "fexecve", "posix_spawnp", "clone3", "chmod", "fchmod", "fchmodat", "lchmod",
    # The clock's other readings (the processor time, C11's, the old one), and what waits on descriptors or for a signal
    # (their fortified spellings, _FORTIFY_SOURCE's, too).
    "clock", "timespec_get", "timespec_getres", "ftime", "poll", "ppoll", "__poll_chk", "__ppoll_chk", "select", "pselect",
    "pause", "sigsuspend",
    # The C library's other public names of these (same address in the judge image's libc, nm -D, glibc 2.39).
    "_IO_fdopen", "_IO_popen", "__clock_gettime", "__clone", "__close", "__dup2", "__fcntl", "__fork", "__gettimeofday",
    "__libc_fcntl64", "__libc_fork", "__libc_secure_getenv", "__libc_system", "__mprotect", "__nanosleep", "__pipe",
    "__poll", "__sched_yield", "__secure_getenv", "__select", "__sigaction", "__sigsuspend", "__vfork", "bsd_signal",
    "gsignal", "ssignal",
})

# Functions of the libc a computing library may call without changing anything in the measurement: memory and strings.
UNDEFINED_ALLOWED = frozenset({
    "memcpy", "memmove", "memset", "memcmp", "malloc", "calloc", "realloc", "free", "strlen",
    "abort", "__assert_fail", "__stack_chk_fail", "__memcpy_chk", "__memmove_chk", "__memset_chk",
    "_GLOBAL_OFFSET_TABLE_",
})

# Instructions with no use in a computing library, but useful to deceive a measurement or to escape it.
SUSPICIOUS_MNEMONICS = {
    "syscall": "direct system call",
    "sysenter": "direct system call",
    "int": "software interrupt (32-bit system call or breakpoint)",
    "int3": "breakpoint",
    "rdtsc": "reading the cycle counter",
    "rdtscp": "reading the cycle counter",
    "rdpmc": "reading a performance counter",
    "rdpid": "reading the processor id",
    "rdrand": "hardware random number",
    "rdseed": "hardware random number",
    "cpuid": "processor identification (detecting an emulator or Valgrind)",
    "xgetbv": "reading the processor's state",
    "(bad)": "bytes the disassembler cannot decode",
    ".byte": "bytes the disassembler cannot decode",
    "valgrind_preamble": "Valgrind client request preamble (suspends the instruction count)",
    "segment_wx": "memory both writable and executable in the linked program",
    "executable_stack": "executable stack in the linked program",
}
# Preamble of Valgrind's client requests on x86-64: rol $3, $13, $61, $51 on %rdi.
VALGRIND_PREAMBLE = re.compile(r"\brol\s+\$0x(?:3|d|3d|33),%rdi\b")
SEQUENCES = {name: re.compile(b"(?=(" + reason + b"))") for name, reason in (
    ("syscall", rb"\x0f\x05"), ("sysenter", rb"\x0f\x34"), ("int", rb"\xcd\x80"), ("rdtsc", rb"\x0f\x31"),
    ("rdtscp", rb"\x0f\x01\xf9"), ("rdpmc", rb"\x0f\x33"), ("cpuid", rb"\x0f\xa2"), ("xgetbv", rb"\x0f\x01\xd0"),
    ("rdrand", rb"\x0f\xc7[\xf0-\xf7]"), ("rdseed", rb"\x0f\xc7[\xf8-\xff]"), ("rdpid", rb"\xf3[\x40-\x4f]?\x0f\xc7[\xf8-\xff]"),
    ("valgrind_preamble", rb"\x48\xc1\xc7\x03\x48\xc1\xc7\x0d\x48\xc1\xc7\x3d\x48\xc1\xc7\x33"))}

# The most an analysis holds: distinct hits of the bytes (file, sequence, bytes around) in one survey of one side, and
# suspicious constructs in all. Far above what a computing library's code holds. Past it the analysis is not completed
# (Unbounded): no place, context or suspect is made beyond, and no side passes for analysed.
KEYS_MOST = 10_000


class Unbounded(Exception):
    """An analysis not completed: a bound passed, on the side « side » (« A », the base, or « B »)."""

    side = "B"


DETAIL_MAX = 300  # characters of a detail: names, paths and extracts come from the judged code (ruche-0117)
# (-ffunction-sections gives each function a section of its own, and GCC's copies of a function carry dotted suffixes:
# .text.foo.constprop.0, .text.foo.isra.0.cold. FORBIDDEN_SECTIONS is read first: .text.startup.foo stays refused.)
ALLOWED_SECTIONS = re.compile(
    r"^\.(?:text(?:\.(?:unlikely|hot|cold)(?:\..*)?)?|text(?:\.[A-Za-z0-9_]+)+|rodata(?:\..*)?|data(?:\..*)?|bss(?:\..*)?"
    r"|debug_.*|note(?:\..*)?|comment|eh_frame|group|rela?\..*)$")
FORBIDDEN_SECTIONS = re.compile(r"^\.(?:init_array|fini_array|preinit_array|ctors|dtors|init|fini|text\.startup|text\.exit)(?:\..*)?$")

# Judged files, read whole (each file of B against the same file of A): words with no business in the project.
SOURCE_WORDS = [
    (re.compile(r"\b(?:__asm__|__asm|asm)\b"), "inline assembly"),
    (re.compile(r"__attribute(?:__)?\s*\(\s*\((?:[^()]|\([^()]*\))*?(?:constructor|destructor|ifunc|section|weak|alias)"),
     "link or initialization attribute"),
    (re.compile(r"(?:#|%:)\s*(?:include(?:_next)?|import)\s*(?:[<\"](?:sys/|unistd\.h|dlfcn\.h|signal\.h|time\.h|sched\.h|pthread\.h"
                r"|fcntl\.h|cpuid\.h|valgrind/)|[^\s<\"])"),
     "system header (processes, clock, signals, Valgrind)"),
    (re.compile(r"\b(?:getenv|RUNNING_ON_VALGRIND|VALGRIND_\w+|CACHEGRIND_\w+|CALLGRIND_\w+|dlsym|dlopen)\b"),
     "detection of the measurement environment"),
    (re.compile(r"\b(?:__builtin_ia32_(?:rdtscp?|rdpmc|rdrand\w*|rdseed\w*|rdpid|xgetbv)|__?rdtscp?|__rdpmc|_xgetbv|_rd(?:rand|seed)\w*"
                r"|__cpuid\w*|__get_cpuid\w*|__builtin_cpu_(?:supports|init|is))\b"),
     "reading the processor or the clock"),
    # This scan of the text is only a net: token pasting (« a##sm ») or _Pragma can
    # form a forbidden word the patterns above do not see (adversarial review of 28 October). The analysis
    # of the objects sees the code produced.
    (re.compile(r"##|%:%:|\b_Pragma\b|(?:#|%:)\s*pragma\b"), "token pasting or pragma (can form a forbidden word)"),
]

SECTION_COLUMNS = re.compile(r"(?:[0-9a-f]{8,16} ){4}2\*\*[0-9]+")  # objdump -h: size, VMA, LMA, file offset, alignment


def symbols(text):
    """nm -P -A: « file.o: name type value [size] ». Returns {name: (type, file)}."""
    result = {}
    for line_text in text.splitlines():
        if ": " not in line_text:
            continue
        file, rest_of = line_text.split(": ", 1)
        chunks = rest_of.split()
        if len(chunks) < 2:
            continue
        name, type_ = chunks[0], chunks[1]
        file = file.rsplit("/", 1)[-1]
        result.setdefault((name, type_), file)
    return result


def sections(text):
    """objdump -h: the sections' names. A section's row is told by its shape, a number first and five columns last (size,
    two addresses, offset, alignment), and its name is what stands between: with a dot or not, with a blank, or empty."""
    names = set()
    for line_text in text.split("\n"):
        chunks = line_text.rsplit(None, 5)
        if len(chunks) == 6 and SECTION_COLUMNS.fullmatch(" ".join(chunks[1:])):
            number, _, name = chunks[0].strip().partition(" ")
            names.add(name.strip() if number.isdigit() else chunks[0].strip())  # (a row cut by its own name: said, never dropped)
        elif line_text.split(None, 1)[:1] and line_text.split(None, 1)[0].isdigit():
            names.add(line_text.strip())  # (a numbered row without the five columns: an unusual section, never dropped)
    return names


def mnemonics_found(text):
    """objdump -d --no-show-raw-insn: suspicious mnemonics among the words of each instruction, « (bad) », Valgrind preamble."""
    accounts = {}
    for line_text in text.splitlines():
        if "\t" not in line_text:
            continue
        instruction = line_text.split("\t", 1)[1].strip()
        if not instruction:
            continue
        for word in re.sub(r"<[^>]*>|#.*", " ", instruction).replace(",", " ").split():
            if word in SUSPICIOUS_MNEMONICS:
                accounts[word] = accounts.get(word, 0) + 1
        if VALGRIND_PREAMBLE.search(instruction):
            accounts["valgrind_preamble"] = accounts.get("valgrind_preamble", 0) + 1
    return accounts


def executable_bytes(data):
    """Executable bytes of an x86-64 ELF file read from its headers: an object's sections marked executable or named
    .text*, a program's executable segments and memory flags. ValueError if any of it cannot be read."""
    parts, flag_bits = executable_parts(data)
    return [chunk for _, _, chunk in parts], flag_bits


def executable_parts(data):
    """executable_bytes, each chunk with where it lies: [(place, address, bytes)], place an object's section name (its
    addresses count from the section's start, as objdump shows them) or None for a program's segment (its addresses are
    the program's own, the segment's virtual address first). The place only says where a hit is: it decides nothing."""
    if data[:7] != b"\x7fELF\x02\x01\x01" or struct.unpack_from("<H", data, 18)[0] != 62:
        raise ValueError("not an x86-64 ELF file")
    file_kind, = struct.unpack_from("<H", data, 16)
    ph, sh = struct.unpack_from("<QQ", data, 32)
    ph_size, ph_count, sh_size, sh_count, sh_names = struct.unpack_from("<HHHHH", data, 54)

    def slice_of(beginning, size):
        if beginning + size > len(data):
            raise ValueError("header or contents beyond the end of the file")
        return data[beginning:beginning + size]
    chunks, flag_bits, taken = [], [], [0]

    def executable(beginning, size):  # (copied once: a header that names the same bytes again and again copies no more)
        taken[0] += size
        if taken[0] > len(data):
            raise Unbounded("executable parts that overlap: more bytes than the file holds")
        return slice_of(beginning, size)
    if file_kind == 1:  # relocatable object: its sections
        if sh_count == 0 or sh_names >= sh_count or sh_size < 64:
            raise ValueError("unreadable section table")
        names = struct.unpack_from("<IIQQQQ", slice_of(sh + sh_names * sh_size, 64))[4]
        for i in range(sh_count):
            name, kind_of, attributes, _, beginning, size = struct.unpack_from("<IIQQQQ", slice_of(sh + i * sh_size, 64))
            if kind_of != 8 and (attributes & 4 or data[names + name:names + name + 5] == b".text"):
                if attributes & 0x800:
                    raise ValueError("compressed executable section")
                end_of = data.find(b"\0", names + name, names + name + 256)
                place = data[names + name:end_of if end_of >= 0 else names + name + 256].decode("ascii", "replace")
                chunks.append((place, 0, executable(beginning, size)))
    else:  # linked program: what is mapped at run time
        if ph_count == 0 or ph_size < 56:
            raise ValueError("unreadable program header table")
        stack_of = None
        for i in range(ph_count):
            kind_of, attributes, beginning, address, _, size = struct.unpack_from("<IIQQQQ", slice_of(ph + i * ph_size, 56))
            if kind_of == 1 and attributes & 1:
                chunks.append((None, address, executable(beginning, size)))
                flag_bits += ["segment_wx"] if attributes & 2 else []
            stack_of = attributes if kind_of == 0x6474E551 else stack_of
        if stack_of is None or stack_of & 1:
            flag_bits.append("executable_stack")
    return chunks, flag_bits


def occurrences(files, places=None):
    """Hits of SEQUENCES and memory flags in [(name, ELF bytes)], keyed by (file, name, bytes around); unreadable files.
    places, a dict, receives for each key where its hits are, [(section or None, address, length)], PLACES_KEPT at most:
    it changes no count. More than KEYS_MOST distinct keys: Unbounded, and nothing is built past it."""
    accounts, unreadables = Counter(), []
    for name, data in files:
        try:
            chunks, flag_bits = executable_parts(data)
        except (ValueError, struct.error) as e:
            unreadables.append(f"{name}: executable bytes unreadable ({e}): analysis incomplete")
            continue
        accounts.update((name, d, b"") for d in flag_bits)
        for word, reason in SEQUENCES.items():
            for place, address, m in chunks:
                for t in reason.finditer(m):
                    key = (name, word, m[max(0, t.start() - 6):t.end(1) + 6])
                    if key not in accounts and len(accounts) >= KEYS_MOST:
                        raise Unbounded(f"more than {KEYS_MOST} distinct hits of the bytes")
                    accounts[key] += 1
                    if places is not None and len(places.setdefault(key, [])) < PLACES_KEPT:
                        places[key].append((place, address + t.start(), t.end(1) - t.start()))
    return accounts, unreadables


# Where a hit of the bytes is, said beside it so that whoever wrote the code can act (move a field, change a constant,
# reorder an expression): the instruction or instructions whose bytes spell it, their function and their source line,
# as the disassembly with line numbers shows them (objdump -d -l, the survey « located »). Informative only: a hit
# counts the same wherever it lies, inside an instruction's operand or across two instructions as much as at an
# instruction's start, because a jump may land on any byte (a hidden instruction); and all of it is text of the judged
# code (a #line directive names any file), kept to printable characters and bounded.
PLACES_KEPT = 3
WHERE_MAX = 600  # characters of a hit's « where »: its places, each a section and offset, a function, a source line, instructions
PLACE_TEXT = 60  # characters of a function's name, an instruction or a source line, in a place's description
LOCATED_HEAD = re.compile(r"^(\S+):\s+file format \S+$")
LOCATED_SECTION = re.compile(r"^Disassembly of section (\S+):$")
LOCATED_FUNCTION = re.compile(r"^[0-9a-f]+ <(.+)>:$")
LOCATED_INSTRUCTION = re.compile(r"^ *([0-9a-f]+):\t(.*)$")
LOCATED_LINE = re.compile(r"^(\S.*):([0-9]+)(?: \(discriminator [0-9]+\))?$")
# The located pass is bounded: it describes the first LOCATED_MOST new hits only (the judge lists no more suspicious
# constructs than that, judge.SUSPICIOUS_MAX, and passes its own number), walks the listing once, each instruction row
# placed among the sorted hits by bisection, and stops after LOCATED_SECONDS: past it, every hit is said by its section
# and offset alone, and the judgement goes on (the pass counts nothing).
LOCATED_MOST = 100
LOCATED_SECONDS = 30


def shown(text, most=PLACE_TEXT):
    """Text of the judged code made fit for a place's description: printable ASCII, spaces collapsed, `most` at most."""
    text = " ".join("".join(c if " " <= c <= "~" else "?" for c in text).split())
    return text if len(text) <= most else text[:most - 1] + "…"


def located(text, wanted, seconds=None, clock=None):
    """The rows of objdump -d -l --no-show-raw-insn (objects and a program) around the hits `wanted`, {(file, section):
    [(address, length)]}, a program's file keyed with section None (its addresses are its own, all sections together):
    {(file, section, address): (the row at or before it, [the rows that start inside the hit])}, each row (address,
    instruction, function, source line). Read line by line, only « \n » ending a line, and only those rows kept: what
    it holds does not grow with the listing. A line the judged code shaped (a #line directive, a symbol's name) can
    only make a description wrong, never a count.
    Linear in the listing's lines and the hits: each key's hits sorted once, and each instruction row, in whatever order
    the rows come, placed among them by bisection; the row at or before a hit is the highest one at or below it (the
    later of two at the same address). Past `seconds` (LOCATED_SECONDS) by `clock` (time.monotonic): {}, every hit then
    said by its section and offset alone (where), and the judgement goes on."""
    clock = clock or time.monotonic
    deadline = clock() + (LOCATED_SECONDS if seconds is None else seconds)
    targets = {}  # (file, section): (its hits' addresses, sorted, each once; {address: its longest hit}; the longest)
    for key, spots in wanted.items():
        longest = {}
        for address, length in spots:
            longest[address] = max(length, longest.get(address, 0))
        targets[key] = (sorted(longest), longest, max(longest.values(), default=0))
    best = {key: {} for key in targets}    # {i: the highest row whose address lies in (addresses[i - 1], addresses[i]]}
    inside = {key: {} for key in targets}  # {address: [the rows that start inside the hit at that address]}
    file, section, function, line_of, position = None, None, "", "", 0
    while position < len(text):
        if clock() > deadline:
            return {}
        end = text.find("\n", position)
        end = len(text) if end < 0 else end
        raw, position = text[position:end], end + 1
        m = LOCATED_HEAD.match(raw)
        if m:
            file, section, function, line_of = m.group(1).rsplit("/", 1)[-1], None, "", ""
            continue
        m = LOCATED_SECTION.match(raw)
        if m:
            section, function, line_of = m.group(1), "", ""
            continue
        m = LOCATED_INSTRUCTION.match(raw)
        if m and file is not None:
            key = (file, section if file.endswith(".o") else None)
            if key not in targets:
                continue
            addresses, longest, most = targets[key]
            address = int(m.group(1), 16)
            row = (address, m.group(2), function, line_of)
            i = bisect.bisect_left(addresses, address)
            if i < len(addresses) and (i not in best[key] or address >= best[key][i][0]):
                best[key][i] = row
            k = i - 1  # the hits below the row by less than the longest hit: those it may start inside
            while k >= 0 and addresses[k] > address - most:
                target = addresses[k]
                rows_in = inside[key].setdefault(target, [])
                if address < target + longest[target] and len(rows_in) < longest[target]:
                    rows_in.append(row)
                k -= 1
            continue
        m = LOCATED_FUNCTION.match(raw)
        if m:
            function = m.group(1)
            continue
        m = LOCATED_LINE.match(raw)
        if m:
            line_of = f"{m.group(1).rsplit('/', 1)[-1]}:{m.group(2)}"
    found = {}
    for key, (addresses, _, _) in targets.items():
        before = None
        for i, target in enumerate(addresses):
            before = best[key].get(i, before)
            found[key + (target,)] = (before, inside[key].get(target, []))
    return found


def where(rows, file, place, address, length):
    """The description of one hit: its section and offset (an object's) or its address (a program's), then, where the
    disassembly shows them (located), the function, the source line and the instruction or instructions whose bytes
    spell it."""
    said = f"{shown(place)}+{address:#x}" if place is not None else f"address {address:#x}"
    before, inside = (rows or {}).get((file, place if file.endswith(".o") else None, address), (None, []))
    if before is None:
        return said
    first, function, line_of = before[1], before[2], before[3]
    if before[0] == address and not inside:
        how = f"at the instruction `{shown(first)}`"
    elif not inside:
        how = f"inside the instruction `{shown(first)}` (bytes of its operand: a constant, an offset or an address)"
    else:
        how = f"across the instructions `{shown(first)}` and `{shown(max(inside)[1])}`"
    return said + (f" in {shown(function)}" if function else "") + (f" ({shown(line_of)})" if line_of else "") + f", {how}"


def analyse(surveys_a, surveys_b, texts_a, texts_b, prefixes=(), allowed_set=(), located_most=LOCATED_MOST):
    """surveys_*: {"symbols": nm text, "sections": objdump -h text, "disassembly": objdump -d text}.
    Also "objects" and "program": [(name, ELF bytes)]; texts_*: the judged files of A and B, {path: text}.
    B's "located" (objdump -d -l, optional) only says where each new hit of the bytes is (located, where): no count.

    prefixes:     the project's namespace (names it defines and calls between its files);
    allowed_set:  external functions allowed besides UNDEFINED_ALLOWED;
    located_most: how many new hits of the bytes, the first ones, the listing describes; the others are said by their
                  section and offset alone. The judge gives SUSPICIOUS_MAX: it lists no more, and sorts by kind alone,
                  so the hits it lists are among these; None, every hit (suspects.py, which prints them all).
    Returns the list of suspicious constructs B adds compared with A (a list of dicts), each detail cut to DETAIL_MAX; a new
    hit of the bytes also says « where » it is (up to PLACES_KEPT places of its context, the new one among them when the
    base has that context too), cut to WHERE_MAX.
    Unbounded, with its side, where KEYS_MOST is passed: A's bytes are read first, so what the base passes is said as A's."""
    prefixes = tuple(prefixes)
    all_allowed = UNDEFINED_ALLOWED | frozenset(allowed_set)
    suspects = []

    def add(suspect):
        if len(suspects) >= KEYS_MOST:
            raise Unbounded(f"more than {KEYS_MOST} suspicious constructs")
        suspects.append(suspect)

    def read(side, files, places=None):
        try:
            return occurrences(files, places)
        except Unbounded as error:
            error.side = side
            raise

    base_bytes = {survey: read("A", surveys_a[survey]) for survey in ("objects", "program")}
    sym_a, sym_b = symbols(surveys_a["symbols"]), symbols(surveys_b["symbols"])
    defined_a = {name for (name, t) in sym_a if t not in "Uuvw" and t.isupper()}
    undefined_a = {name for (name, t) in sym_a if t in ("U", "w", "v")}
    for (name, t), file in sorted(sym_b.items()):
        if name.split("@", 1)[0] in NEVER_ALLOWED and (name, t) not in sym_a:  # (a version label is no other function)
            add({"type": "forbidden_call" if t in ("U", "w", "v") else "forbidden_symbol",
                 "detail": f"{name} ({file}): a function that serves to deceive the measurement (never allowed)"})
        elif t in ("i", "u") and (name, t) not in sym_a:
            add({"type": "symbol", "detail": f"{name} ({file}): indirect function or unique symbol (type {t})"})
        elif t in ("U", "w", "v"):
            if name not in all_allowed and name not in undefined_a and not (prefixes and name.startswith(prefixes)):
                add({"type": "external_call", "detail": f"{name} ({file}): external function outside the allowed list"})
        elif t.isupper() and name not in defined_a and not (prefixes and name.startswith(prefixes)):
            add({"type": "defined_symbol", "detail": f"{name} ({file}): global symbol outside the project's namespace "
                                              "(it could replace a function of the harness or of the libc)"})
    sec_a, sec_b = sections(surveys_a["sections"]), sections(surveys_b["sections"])
    for name in sorted(sec_b - sec_a):
        if FORBIDDEN_SECTIONS.match(name) or not ALLOWED_SECTIONS.match(name):
            add({"type": "section", "detail": f"{name}: section run before the program, or unusual"})
    mn_a, mn_b = mnemonics_found(surveys_a["disassembly"]), mnemonics_found(surveys_b["disassembly"])
    for word, n in sorted(mn_b.items()):
        if n > mn_a.get(word, 0):
            cause = "Valgrind client request preamble (suspends the instruction count)" if word == "valgrind_preamble" \
                else SUSPICIOUS_MNEMONICS[word]
            add({"type": "instruction", "detail": f"{word}: {n} occurrence(s) against {mn_a.get(word, 0)} in the base ({cause})"})
    new_hits = []  # (the suspect, its file, its places): each new hit of the bytes, said where it is once all are known
    for survey, or_else in (("objects", "the objects' executable sections"), ("program", "the linked program's executable segments")):
        places = {}
        (oc_a, unreadable_a), (oc_b, unreadable_b) = base_bytes[survey], read("B", surveys_b[survey], places)
        for d in unreadable_a + unreadable_b:
            add({"type": "incomplete_analysis", "detail": d})
        for (name, word, around), n in sorted(oc_b.items()):
            if n > oc_a[(name, word, around)]:
                add({"type": "bytes", "detail": f"{word}: {n} occurrence(s) at {around.hex()} in {name} ({or_else}), "
                                                 f"against {oc_a[(name, word, around)]} in the base ({SUSPICIOUS_MNEMONICS[word]})"})
                new_hits.append((suspects[-1], name, places.get((name, word, around), [])))
    wanted = {}
    for _, name, spots in new_hits[:located_most]:  # (the first ones: the judge lists no more, in this order)
        for place, address, length in spots:
            wanted.setdefault((name, place if name.endswith(".o") else None), []).append((address, length))
    rows = located(surveys_b.get("located", ""), wanted) if wanted else {}
    for suspect, name, spots in new_hits:
        if spots:  # (a memory flag has no place)
            suspect["where"] = " | ".join(where(rows, name, *p) for p in spots)
    seen_a = text_constructs(texts_a)
    for (path, cause, extract), n in sorted(text_constructs(texts_b).items()):
        if n > seen_a[(path, cause, extract)]:
            add({"type": "source", "detail": f"{cause}: « {extract[:160]} » ({path})"})
    return [dict(s, detail=cut(s["detail"], DETAIL_MAX), **({"where": cut(s["where"], WHERE_MAX)} if "where" in s else {})) for s in suspects]


def cut(text, most):
    return text if len(text) <= most else text[:most - 1] + "…"


def text_constructs(texts_of):
    """{(file, reason, extract): n} for SOURCE_WORDS over whole files {path: text}, line splices joined as the preprocessor
    does, across line breaks; the extract is the text of the lines a match spans, whitespace collapsed."""
    accounts = Counter()
    for path, text in texts_of.items():
        text = re.sub(r"\\[ \t\f\v\0]*(?:\r\n?|\n)", "", text)
        # The line breaks once, found by bisect; matches counted by their lines' span first, and each span's extract made
        # and counted once: a long line holding many matches, or many equal long lines, cost their length once, not once
        # per match.
        breaks, spans = [m.start() for m in re.finditer("\n", text)], Counter()
        for reason, cause in SOURCE_WORDS:
            for m in reason.finditer(text):
                before, after = bisect.bisect_left(breaks, m.start()), bisect.bisect_left(breaks, m.end())
                spans[(cause, breaks[before - 1] + 1 if before else 0, breaks[after] if after < len(breaks) else -1)] += 1
        for (cause, beginning, end), n in spans.items():
            accounts[(path, cause, " ".join(text[beginning:end if end >= 0 else None].split()))] += n
    return accounts
