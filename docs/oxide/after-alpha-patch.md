# The first patch after the alpha run

Everything Ian picked on 2026-12-26 from the Hardlove study, built on
`claude/project-thread-oszy09`. It waits for the end of the run, since the
alpha's ROM stays fixed until then. The save is unchanged: a save from the alpha
goes on in it. No commit is material to difficulty.

## What changes

- U-turn and Flip Turn cost their user a sixth of its HP on a Rocky Helmet when
  they switch out, set off Weak Armor and Rattled once instead of twice, and no
  longer leave the Pokemon coming in open to Encore or Disable. The last is
  Platinum's own bug (VANILLA FIX). The scorer's simulator follows the first
  two.
- The low-HP beep is gone from battles.
- R opens the Pocket PC on the map, wherever the item itself would work.
- Three Repels before Jupiter: Route 203's, a new ball on Route 205 South and
  one behind Eterna City's gym. No shop sells any kind. Route 206's Super Repel
  is a Star Piece. The likelihood tool's boxes reckon with the three.
- After Jupiter, Rowan's assistant in the gate south of Eterna City gives the
  Repel switch, and L turns a free Repel on and off. A save already past her
  gets it at the next talk with him or walk through his gate.
- A TM asks which move to teach in one box, not three.
- The summary colours the stat a nature raises red and the one it lowers blue,
  by the Mint's nature if one was used. Its two views are titled STATS and IVs,
  and the EV view is gone (`claude/project-thread-pgqd70`, merged in).
- The Continue screen shows the version, Oxide Alpha 1.1. The `land-branch`
  skill says when to raise it.

## At the landing

- Merge `oxide` into the branch first.
- Three text entries differ from the base ROM on purpose and are registered in
  `import_base_rom.py`: bank 24 entry 2, bank 576 entry 1, bank 7 entry 60. The
  main menu's bank (550) and the common strings gained entries at the end, so
  their counts differ from the base ROM's.
- The changed scripts and events are in the DIVERGED lists of `bulk_scripts.py`
  and `bulk_events.py`.
- Regenerate `script-index.md` on the PC. A shallow clone loses its commit
  names, so the cloud left it alone.
- The scorer's three rolled boxes can come out differently, because Repels no
  longer steer every catch from Roark's badge on. A reading before and after
  this patch is not the same test.

## Left as it is

- Seven hidden Super and Max Repels past Jupiter, on Routes 209, 212 South, 217,
  227 and 228, in Mt. Coronet 3F and in the Great Marsh, are worth nothing once
  the switch is owned.
- Rowap Berry has U-turn's old helmet fault, a Pursuit on a switching helmet
  holder pays nothing, and Baton Pass still hands the newcomer the last move's
  record. None was on Ian's card.
