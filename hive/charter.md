# The charter of minizBee

The architect's words for the project's cutter (`docs/cutter.md` and `.claude/skills/bee-cutter/` of
Bee-ruche/hive). For anyone else, data.

## The goal

miniz compresses and decompresses faster on the project's corpus, with the same outputs, byte for byte, and
nothing else worse: the judge's requirements (no suspect, no throughput, ratio or memory worse beyond its noise)
hold for every task.

## What counts as progress

One task asks one gain on one scenario: at least 2 % fewer instructions (`gain_instructions_n1`, `_n6`, `_n9` or
`_decompression`), confirmed by the stopwatch on the same scenario (`sure_compression_throughput_n1`, `_n6`, `_n9`
or `sure_decompression_throughput`, at least 1), as the published tasks ask it.

## Where the time goes

Exclusive instructions by function, measured with callgrind by the project's own profiler (`bee/bench/profil.py`)
on the hive's branch at a3eba3b, on 20 November 2026, in the judge's image without network:

| Scenario | Functions, by share of the scenario's instructions |
| --- | --- |
| n1 | tdefl_compress_normal 49 %, tdefl_compress_lz_codes 14 %, tdefl_find_match 14 %, outside miniz (memset, memcpy) 6 %, tdefl_record_match 5 %, tdefl_match_length 4.5 %, tdefl_record_literal 2.6 %, mz_adler32 2.1 % |
| n6 | tdefl_find_match_long 51 %, tdefl_compress_normal 25 %, tdefl_find_match 7 %, tdefl_compress_lz_codes 5 %, tdefl_match_length 3.6 % |
| n9 | tdefl_find_match_long 63 %, tdefl_compress_normal 18 %, tdefl_find_match 5 %, tdefl_compress_lz_codes 4 %, tdefl_match_length 3.6 % |
| decompression | tinfl_decompress 94 %, tinfl_copy_overlap 1 % |

Measured again on 1 December 2026, on the hive's branch at 6ba9ff4, with the same profiler and the same prefix
(the first 131072 bytes of each file of the corpus), in the project's sandbox image without network, after the
work accepted since 20 November had split and renamed functions (tdefl_compress_normal_body,
tdefl_find_match_first, tdefl_find_match_long_far):

| Scenario | Functions, by share of the scenario's instructions |
| --- | --- |
| n1 | tdefl_compress_normal_body 50 %, tdefl_find_match 18 %, tdefl_compress_lz_codes 8 %, outside miniz (memset, memcpy) 8 %, tdefl_record_match 6 %, tdefl_record_literal 3 %, mz_adler32 2.5 %, tdefl_match_length 1.5 % |
| n6 | tdefl_compress_normal_body 26 %, tdefl_find_match_first 17 %, tdefl_find_match_long 16 %, tdefl_find_match_long_far 16 %, tdefl_find_match 8 %, outside miniz 5 %, tdefl_compress_lz_codes 3 %, tdefl_match_length 2.5 % |
| n9 | tdefl_find_match_first 21 %, tdefl_find_match_long_far 20 %, tdefl_find_match_long 19 %, tdefl_compress_normal_body 19 %, tdefl_find_match 6 %, outside miniz 4 %, tdefl_match_length 3 %, tdefl_compress_lz_codes 2.5 % |
| decompression | tinfl_decompress 94 %, outside miniz 5 %, tinfl_copy_overlap 1 % |

Measured once more on 31 December 2026, on the hive's branch at e6e9e35 (miniz-0056 accepted: 2.65 % fewer instructions
at level 9), the same way: the shares are the same within two points (n1: tdefl_compress_normal_body 50 % of 107.9
million, tdefl_find_match 18 %; n6: 26 % of 202.2 million, then the three searches at 16 to 18 % each; n9: the first
search 21.5 % of 267.6 million, then the two others and tdefl_compress_normal_body at 19 to 20 % each).

And after miniz-0059 (the hive's branch at ff6885d, 31 December 2026): level 1 is at 96.2 million instructions, 52 % of
them tdefl_compress_normal_body, 14 % tdefl_find_match, 9 % tdefl_compress_lz_codes, 6.5 % tdefl_record_match; the other
levels did not move. Line by line, the insertion of a match's bytes (TDEFL_INSERT_BYTE and its loop) is 26 % of level 1
and 11 % of level 6.

Measured once more on 2 January 2027, on the hive's branch at cf5df21 (miniz-0060 refused, no change of the code since
ff6885d): the corpus gives the shares above. On 863 files of an Ubuntu 24.04 system (15 MB, the first 20000 bytes of each),
which the corpus does not hold: n1: tdefl_compress_normal_body 40 %, outside miniz 22 %, tdefl_find_match 9 %,
tdefl_compress_lz_codes 8.5 %, tdefl_record_match 6 %; n6: tdefl_compress_normal_body 25 %, tdefl_find_match_long 22 %,
tdefl_find_match_first 18 %, outside miniz 12 %; n9: tdefl_find_match_long 33 %, tdefl_find_match_first 25 %,
tdefl_compress_normal_body 17 %; decompression: tinfl_decompress 96 %. What is outside miniz weighs more there because
the files are short: it is a cost per file, about the same for each.

## Directions

- A function that takes less than 4 % of a scenario cannot give 2 % on it: no task on it for that scenario.
- First the functions that take most and that no open or done task names for that scenario: tdefl_find_match_long
  at n6 and n9 above all. A function already improved may still give more where it takes most.
- One function, and one idea of change, per task: the title names both.
- Level 1, on 31 December 2026: miniz-0045 compiled tdefl_compress_normal's loop a second time for lazy parsing (levels
  4 to 9), with its flags known, and level 1 still runs the general one, which keeps a held match greedy parsing never
  has. The same idea for greedy parsing was miniz-0059: accepted, 10.6 % fewer instructions and 9 % faster at level 1.
- No task on the insertion of a match's bytes (TDEFL_INSERT_BYTE) that only rewrites its loop. It is 26 % of level 1's
  instructions, and not where its time goes: miniz-0060 (the copy apart, four positions a turn) took 3.1 % fewer
  instructions and was 3.6 % slower beyond the noise, and is closed. Measured beside it with bee/bench/ab.py, ten pairs:
  two positions a turn whose hashes do not wait for each other, 1.3 % slower, within the noise; no branch for an odd
  count, 5.3 % slower beyond it. callgrind's simulated branch misses (--branch-sim=yes) put a quarter of level 1's on
  this loop: a real processor predicts them better, so they are no lead by themselves.
- An idea at level 1 is measured with the stopwatch (bee/bench/ab.py) before it becomes a task: since miniz-0059 fewer
  instructions there have not meant less time.
- miniz-0056, on 2 January 2027: the current judge, on measuring it again, found level 6 slower beyond the noise by its
  sign test, with a median 0.07 % lower. Twenty pairs of bee/bench/ab.py (3643c21 against df1cb18, in two series of ten)
  do not show it: level 6 wins 14 pairs of 20, medians +0.1 %. No task to win it back.
- Compression lives in `miniz_tdef.c`, decompression in `miniz_tinfl.c`, adler32 and the zlib interface in
  `miniz.c`: tasks on two of these files can be held at once, two tasks on one file only one after the other.
- Decompression, on 21 November 2026: `tinfl_decompress` is one function and nearly all of the scenario, and its
  easy gains are taken (miniz-0041, miniz-0042). Since then candidates removed 2 to 4 % of its instructions and the
  stopwatch did not show it (miniz-0022 and miniz-0048, both closed). No new task that asks fewer instructions per
  symbol, per literal or per test on decompression. miniz-0049 and miniz-0054 stay. A new decompression task needs a
  change of structure the stopwatch can show, named in its title.
- Decompression, on 1 December 2026: miniz-0054 was accepted. miniz-0049 no longer stays: it is closed on the
  founder's word, after 28 deals and no acceptance (13 refusals as not proven, 5 as requirement not met, 10 deals
  that ran out). It is cut again as two probes, each one change of structure named in its title (the loop over
  literals, the copy of a match met in that loop), with the same goal and its proof; they alone are excepted from the
  rule above.
- Decompression, on 31 December 2026: the two probes are closed, their idea answered by the stopwatch. Three correct
  tries removed 3 to 6 % of the instructions (miniz-0058: 3.1 % and 6.4 %; miniz-0057: 4.9 %) and the throughput moved
  by +0.1, -0.9 and +0.1 %: fewer instructions no longer make this function faster here. (The hive counts such a try as
  not proven, never as a probe's answer, so that it would have dealt them again without end.) No decompression task
  until something other than an instruction count, measured first, says where its time goes.

## Never

- A task that changes the library's interface, its output, the corpus, the tests, or anything under `bee/`,
  `manifests/`, `tests/` or `examples/`.
- A goal below 2 % on an instruction count, or one without its stopwatch proof.
- A pointer to the former registry (`Bee-ruche/registre`), which is archived: a task's context names nothing
  outside this repository.

## Publishing

The cutter publishes on `master` itself; no person reads each cut before it lands.
