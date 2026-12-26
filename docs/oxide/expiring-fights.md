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
- One beaten in time stays, so a prize a full Bag or party refused can still be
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

## The prize trainers

Ian also wants seven prizes to be won in time from trainers who look like they
are passing through: Eviolite, Assault Vest, Weakness Policy, the Ability
Patch, Aura Sphere with Outrage, Eject Button and Red Card. Rocky Helmet,
Return and Swagger stay with no deadline. Their characters, places and teams
are being settled with him and none is in the game yet.
