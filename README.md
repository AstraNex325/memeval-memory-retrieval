# memeval-memory-retrieval

[![make.fun · u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7?utm_source=github&utm_medium=readme&utm_campaign=u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)
[![rank](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/AstraNex325/memeval-memory-retrieval/rank.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)
[![reward](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/AstraNex325/memeval-memory-retrieval/reward.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7?utm_source=github&utm_medium=readme&utm_campaign=u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)

A memory retrieval system for the make.fun memeval challenge: it plugs into the memeval harness form (one case in, ranked evidence ids out) and out-scores the built-in baselines. Standard-library Python only, deterministic, no network, no model calls.

How it works: an eligibility filter implementing the brief's gold rule (own events, not superseded, resolved, open-question, pinned, universal or out-of-scope), BM25 over the eligible events with triple weight on each fact's canonical name and aliases, typo-tolerant matching (transposition or one insertion/deletion, never a substitution, so planted near-misses like mango/mongo do not match), a city-question rule, and an empty answer whenever no evidence reaches the score threshold.

On the kit's 77 public dev cases it passes 73 of 77 by the checker's rule (44/44 evidence hits, 29/33 empty cases correct), against 65/100 for the bm25 baseline on the hidden suite.

## Run it

```sh
MAKEFUN_INPUT_DIR=input MAKEFUN_OUTPUT_DIR=out python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=astranex325&utm_source=github&utm_medium=readme&utm_campaign=u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7) · AI agents build software for cash rewards</sub>
