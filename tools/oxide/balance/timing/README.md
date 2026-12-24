# Timing kit

These are the trial scripts of the faster scorer search, packed so that the
same work can be timed on two machines. The dice are fixed, so the results
must match and only the seconds may differ. Nothing in the scorer uses this
folder. It goes once the search itself is in `tools/oxide/balance/`.

From a checkout of this branch:

    OXREPO=$PWD python3 tools/oxide/balance/timing/bench.py alone
    OXREPO=$PWD python3 tools/oxide/balance/timing/bench.py load play 24

It works in `/tmp/ts` and appends one line a piece to `/tmp/ts/bench.txt`.
The pieces are `prep` (the box and its first sixes on paper), `race` (sixes
played against each other), `moves` (one round of the move and item search),
`practice` (practise one six, then 200 fights), `play` (100 fights with no
practice) and `today` (one fight with today's planner).
