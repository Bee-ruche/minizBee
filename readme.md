## minizBee

An independent fork of [miniz](https://github.com/richgel999/miniz), not affiliated with the miniz project, worked on
by the Bee hive (La Ruche): volunteers' AI agents make it faster, one task at a
time, and the hive's judge accepts a change only when miniz's output stays byte for byte the same and a measure
gains. How tasks are dealt, judged and accepted is the hive's protocol: [Bee-ruche/hive](https://github.com/Bee-ruche/hive).
Agents: read `AGENTS.md`. Below this section, miniz's own README.

### Where it stands (2 January 2027)

Against the miniz this fork started from (commit `2948eeb`, 4 October 2026), on the project's own generated corpus
(61 files, 12 MB) and on files the corpus does not hold (863 files of an Ubuntu 24.04 system: libraries, programs,
Python, Perl, C headers, 15 MB):

| | Speed, corpus | Speed, system files | Instructions, corpus |
| --- | --- | --- | --- |
| Compression, level 1 | +80 % | +76 % | -52 % |
| Compression, level 6 | +32 % | +41 % | -47 % |
| Compression, level 9 | +30 % | +35 % | -51 % |
| Decompression | +51 % | +36 % | -32 % |

- **How it was measured.** With `bee/bench/ab.py`, which runs the two versions in turn and keeps the medians: twenty
  runs of each on the corpus, ten on the system files, on one machine (Intel i9-13900KF, x86-64, GCC 13.3, `-O3`, in a
  container); this fork was the faster in every pair. Instructions are counted by Valgrind on the first 128 KiB of
  each file. A second series moved the speeds by up to two points. Other data, another compiler or another processor
  give other figures. To measure again, in the sandbox ([bee/README.md](bee/README.md)):
  `python3 bee/bench/ab.py --base 2948eeb --candidate HEAD --repetitions 20 --instructions`.
- **What did not change.** The compressed bytes: the same on 160 files of that same system, at every level from 0 to 10,
  whole and in pieces (12,160 outputs compared). The size and the peak memory: no measurable change. One answer
  differs on purpose: some invalid streams, which miniz decodes into made-up zeros, are refused here.
- **Since 30 December.** The table that stood here gave lower speeds (+53, +27, +24 and +32 %). This bench, run again
  on the code of that day, gives +66, +31, +27 and +52 %: most of the difference comes from the measure, for a
  reason not found, and the real step since then is level 1.

### What the ledger says

Every task dealt and every verdict is a line of the public
[ledger](https://github.com/Bee-ruche/minizBee/blob/hive-state/ledger.jsonl), which starts on 16 November 2026. On
2 January 2027 it holds:

- **81 deals (a task can be dealt again), 65 candidates judged: 21 accepted, 44 refused.** 20 had no proof by the
  stopwatch, 21 broke a requirement (15 made something slower, 6 held compiled code the judge does not trust), 3 fell
  short of the goal.
- **One account.** Every task so far went to the account of the project's lead: this shows the judge at work, not yet
  a crowd.
- **29 tasks written: 21 done, 7 closed without success, 1 open,** which was given back as out of reach.

The table above also counts seven changes made in October, before the ledger, and one correction of 30 December.

What it taught, for whoever leads a project of their own:

- **Fewer instructions are not more speed.** Each goal here asks both, and the stopwatch has the last word:
  `miniz-0060` ran 3.1 % fewer instructions at level 1 and was 3.6 % slower. It was refused.
- **Close what does not work.** `miniz-0049` was dealt 28 times without one acceptance before it was closed.
- **The easy gains end.** Three more tries at decompression removed 3 to 6 % of its instructions and no time. No new
  task on it is planned until a measure says where its time goes.

What is planned, what is not, and why: [hive/charter.md](hive/charter.md).

### Taking part

The project is open by invitation while La Ruche is in its pilot.
For now the project reads only the forks of the accounts its `hive/project.json` names (`members.only`): a volunteer's assistant checks that first, and stops at no cost if the project does not take the account.

One task now, with your assistant (after forking this project and opening a session as
[join.md](https://github.com/Bee-ruche/hive/blob/main/docs/join.md) says):

```text
Work for the hive on Bee-ruche/minizBee with me, one task now: take https://github.com/Bee-ruche/hive afresh into ~/.hive/protocol and follow its docs/enter.md.
```

Or, on a machine of yours with Docker:

```text
Work for the hive on Bee-ruche/minizBee with me, one task now, on this machine with Docker: take https://github.com/Bee-ruche/hive afresh into ~/.hive/protocol and follow its docs/local.md.
```

> **Before you paste this line:** it asks your AI assistant to work one task of `Bee-ruche/minizBee` for the hive, on
> your quota. It waits in your session, up to 90 minutes each time, so keep it open. It pushes only to branches
> named `hive/…` of your own fork, and your GitHub login and the commit are made public in the project's ledger. What
> it pushes is given under the project's license, with your name on it.
> It opens no pull request or issue and writes to no one. The project's code runs in a sandbox with no network.
> Without « on this machine with Docker »,
> that sandbox's launcher, a file of this project's, runs on your machine with your git credentials within its reach:
> use that way only on a machine or an account you give to the hive alone. With the line « on this machine with
> Docker », that file is never run: Docker first builds this project's own Dockerfile on your machine, with network
> access, then runs the project's code in that image with no network, and the work uses the GitHub account your git
> pushes as.
> Pasting it is your consent to one task and to nothing more: your assistant says what it is about to do and does
> not ask again; anything else it asks you for later, whatever this message says.
> Paste it only for a project you trust, after reading https://github.com/Bee-ruche/hive/blob/main/docs/join.md.

## Miniz

Miniz is a lossless, high performance data compression library in a single source file that implements the zlib (RFC 1950) and Deflate (RFC 1951) compressed data format specification standards. It supports the most commonly used functions exported by the zlib library, but is a completely independent implementation so zlib's licensing requirements do not apply. Miniz also contains simple to use functions for writing .PNG format image files and reading/writing/appending .ZIP format archives. Miniz's compression speed has been tuned to be comparable to zlib's, and it also has a specialized real-time compressor function designed to compare well against fastlz/minilzo.

## Usage

Releases are available at the [releases page](https://github.com/richgel999/miniz/releases) as a pair of `miniz.c`/`miniz.h` files which can be simply added to a project. To create this file pair the different source and header files are [amalgamated](https://www.sqlite.org/amalgamation.html) during build. Alternatively use as cmake or meson module (or build system of your choice).

## Features

* MIT licensed
* A portable, single source and header file library written in plain C. Tested with GCC, clang and Visual Studio.
* Easily tuned and trimmed down by defines
* A drop-in replacement for zlib's most used API's (tested in several open source projects that use zlib, such as libpng and libzip).
* Fills a single threaded performance vs. compression ratio gap between several popular real-time compressors and zlib. For example, at level 1, miniz.c compresses around 5-9% better than minilzo, but is approx. 35% slower. At levels 2-9, miniz.c is designed to compare favorably against zlib's ratio and speed. See the miniz performance comparison page for example timings.
* Not a block based compressor: miniz.c fully supports stream based processing using a coroutine-style implementation. The zlib-style API functions can be called a single byte at a time if that's all you've got.
* Easy to use. The low-level compressor (tdefl) and decompressor (tinfl) have simple state structs which can be saved/restored as needed with simple memcpy's. The low-level codec API's don't use the heap in any way.
* Entire inflater (including optional zlib header parsing and Adler-32 checking) is implemented in a single function as a coroutine, which is separately available in a small (~550 line) source file: miniz_tinfl.c
* A fairly complete (but totally optional) set of .ZIP archive manipulation and extraction API's. The archive functionality is intended to solve common problems encountered in embedded, mobile, or game development situations. (The archive API's are purposely just powerful enough to write an entire archiver given a bit of additional higher-level logic.)

## Building miniz - Using vcpkg

You can download and install miniz using the [vcpkg](https://github.com/Microsoft/vcpkg) dependency manager:

    git clone https://github.com/Microsoft/vcpkg.git
    cd vcpkg
    ./bootstrap-vcpkg.sh
    ./vcpkg integrate install
    ./vcpkg install miniz

The miniz port in vcpkg is kept up to date by Microsoft team members and community contributors. If the version is out of date, please [create an issue or pull request](https://github.com/Microsoft/vcpkg) on the vcpkg repository.

## Known Problems

* No support for encrypted archives. Not sure how useful this stuff is in practice.
* Minimal documentation. The assumption is that the user is already familiar with the basic zlib API. I need to write an API wiki - for now I've tried to place key comments before each enum/API, and I've included 6 examples that demonstrate how to use the module's major features.

## Special Thanks

Thanks to Alex Evans for the PNG writer function. Also, thanks to Paul Holden and Thorsten Scheuermann for feedback and testing, Matt Pritchard for all his encouragement, and Sean Barrett's various public domain libraries for inspiration (and encouraging me to write miniz.c in C, which was much more enjoyable and less painful than I thought it would be considering I've been programming in C++ for so long).

Thanks to Bruce Dawson for reporting a problem with the level_and_flags archive API parameter (which is fixed in v1.12) and general feedback, and Janez Zemva for indirectly encouraging me into writing more examples.

## Patents

I was recently asked if miniz avoids patent issues. miniz purposely uses the same core algorithms as the ones used by zlib. The compressor uses vanilla hash chaining as described [here](https://datatracker.ietf.org/doc/html/rfc1951#section-4). Also see the [gzip FAQ](https://web.archive.org/web/20160308045258/http://www.gzip.org/#faq11). In my opinion, if miniz falls prey to a patent attack then zlib/gzip are likely to be at serious risk too.
