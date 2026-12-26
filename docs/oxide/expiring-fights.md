# Prize fights that leave with their split

Ian's design (2026-12-25), after Mira's rescue (`mira-rescue.md`): an optional
fight with a good prize, meant for one split, is gone once that split's Leader
is beaten. The fight is a choice to make in time, and an easier fight later is
no way round it.

## The six set fights

| Fight | Prize | Gone with | What is left |
|---|---|---|---|
| Dahlia, Game Corner | one Mint | Wake, the Fen Badge | the prize counter opens |
| Darach and Caitlin, Pokemon Mansion | the Manaphy Egg | Wake, the Fen Badge | the way into the Mansion opens |
| The five maids and Lady Celeste | the Ability Capsule | Wake, the Fen Badge | the maid says it is over |
| Thorton, Ironworks Hall | one of the other two starters | Byron, the Mine Badge | nothing |
| Argenta, Pal Park | three Bottle Caps | Byron, the Mine Badge | nothing |
| The Restaurant's five meals | one Mint | Volkner, the Beacon Badge | the chef's special |

Dahlia leaves at Wake and not at Maylene, since Ian built her to be reached in
Maylene's split and beaten in Wake's. "Both open, prize lost" is his pick for
the places Dahlia and Darach guard: a player who waits loses the Mint and the
Egg, never the counter's TMs or the Mansion's rooms.

Staying as they are: the chef's special, Flint and Volkner's double, and every
prize trainer not named below. Marley, Palmer and Route 224 are Ian's other
design. A fight that opens after Volkner has no deadline.

## The rules every one of them follows

- Each says before the fight, and again when the player says no, which Leader
  ends it. None of them starts a fight by sight.
- One of the six beaten in time stays, so a prize a full Bag or party refused can still be
  fetched after the badge.
- Nothing is stored for it. The map's transition script checks the badge and
  the trainer's own beaten flag, and hides the character with a map-local flag
  (`FLAG_MAP_LOCAL_0x01`), which the game clears on every map change. So it
  costs the save nothing, and any save already past the badge follows the rule.
- Pal Park's double can still be won after Byron. Argenta then does not come.
- The office maid, who used to say that Darach keeps the Egg, says he took it
  home if he left unbeaten.

The scenes in `tools/oxide/savemaker/scenes.py`, under "gone with their
split", play each case: gone after the badge, still there if beaten first, and
what is left behind.

## The seven prize trainers

Ian also wanted seven prizes to be won in time, from trainers who look like they
are passing through (2026-12-25). He approved the cast and the teams the same
day. Rocky Helmet, Return and Swagger stay with no deadline.

| Trainers | Where | Prize | Gone with |
|---|---|---|---|
| Idol Dolly, filming a farewell video | Route 205, north of Eterna Forest | Eviolite | Gardenia, the Forest Badge |
| Cowgirl Jo and Rancher Hank, a double | Route 229 | Assault Vest | Cyrus in the Distortion World |
| Scientist Janus | Route 228 | Ability Patch | Cyrus in the Distortion World |
| Nima and Blaise, a double | Route 225 | TM21 Aura Sphere and TM70 Outrage | Cyrus in the Distortion World |
| Gentleman Percy, selling insurance | Sunyshore City | Weakness Policy | Volkner, the Beacon Badge |
| Bingo and then Orsino, a circus | Route 222 | Eject Button, then Red Card | Volkner, the Beacon Badge |

The circus is two battles with no healing between them. Each act pays at once,
and a player who loses the thread after the first act can come back for the
second. Dolly keeps clear of Eterna Forest, where Cheryl could be the player's
partner.

They follow the rules above with one difference: they are travellers, so once
beaten and paid they leave with everybody else. Only one still holding a prize
that a full Bag refused stays after the deadline.

The trainers who held these prizes before keep their battles and have no prize
now. Ace Trainer Jose still gives TM64. Ace Trainer Deanna is gone, and Nima and
Blaise read out Charon's first digit in her place (`charon-build.md`). Each
prize keeps the flag it had, so a save that was already paid is not paid twice.
`save-layout.md` has the trainer slots.

The simple player, going in blind with six strong Pokemon picked at random:

| Fight | Won | Pokemon lost |
|---|---|---|
| Dolly | 94% | 2.0 |
| Jo and Hank | 75% | 4.7 |
| Janus | 21 to 36% | 5.1 to 5.6 |
| Nima and Blaise | 40% | 5.1 |
| Percy | 78% | 3.3 |
| The circus, both acts | 75% | 4.0 |

`tools/oxide/savemaker/scenes.py` plays each of them five ways: the battle and
its prize, turned down, gone with the deadline, gone once paid, and still there
with a prize the Bag refused.
