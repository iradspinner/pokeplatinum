# Cyrus 3's build: two teams behind one Dusknoir

Cyrus 3 is the Distortion World fight, his ace at the cap of 65 and the last climax before the Elite Four. Dusknoir always leads and Gyarados is always the ace in the last slot. The four between them are one of two sets, Blades or Minds, and the player learns which only once something other than Dusknoir comes out. The idea is Ian's, after Renegade Platinum's Elite Four, and he approved the teams and their difficulty on 2026-12-22 ("1A 2A I think this looks pretty good to me"). Nobody has fought either team yet.

Each save file meets one of the two, fixed when the save is started. A reset, or a lost battle, meets the same one again (Ian's pick, 2026-12-22).

## The teams

Both teams:

| Member | Level | Ability | Item | Nature | Speed | Moves |
|---|---:|---|---|---|---:|---|
| Dusknoir (lead) | 64 | Levitate | Lum Berry | Relaxed | 73 | Poltergeist, Ice Punch, Will-O-Wisp, Pain Split |
| Gyarados (ace, last) | 65 | Moxie | Wacan Berry | Jolly | 143 | Waterfall, Earthquake, Stone Edge, Dragon Dance |

Blades, the mostly physical four:

| Member | Level | Ability | Item | Nature | Speed | Moves |
|---|---:|---|---|---|---:|---|
| Dialga | 64 | Pressure | Leftovers | Modest | 140 | Flash Cannon, Dragon Pulse, Earth Power, Thunder Wave |
| Tapu Bulu | 64 | Telepathy | Big Root | Adamant | 120 | Horn Leech, Close Combat, Stone Edge, Bulk Up |
| Ceruledge | 64 | Flash Fire | Focus Sash | Hasty | 146 | Bitter Blade, Poltergeist, Shadow Sneak, Swords Dance |
| Nidoking | 64 | Sheer Force | Life Orb | Naughty | 133 | Poison Jab, Earthquake, Ice Punch, Fire Punch |

Minds, the special four:

| Member | Level | Ability | Item | Nature | Speed | Moves |
|---|---:|---|---|---|---:|---|
| Palkia | 64 | Pressure | Leftovers | Modest | 152 | Spacial Rend, Surf, Thunderbolt, Roar |
| Tapu Fini | 64 | Telepathy | Big Root | Bold | 133 | Scald, Draining Kiss, Leech Seed, Calm Mind |
| Armarouge | 64 | Flash Fire | Charcoal | Timid | 132 | Armor Cannon, Psychic, Aura Sphere, Nasty Plot |
| Nidoqueen | 64 | Sheer Force | Life Orb | Mild | 122 | Sludge Bomb, Earth Power, Ice Beam, Toxic Spikes |

The AI flags are Basic, Evaluate Attack, Expert and Prioritize Extremes on both. Every member but Nidoking has a setup or status move, answering Ian's note that the recent bosses were nearly all attacks. No item or nature repeats inside a team, and each team has two legendaries. Two members of each team are weak to Dark and two to Ghost, the shared weakness Ian found in the first eight picks (which had Mew and Mewtwo). No Pokemon repeats across Cyrus's three fights, so Salamence is gone.

## How hard it is

Two simple simulated players fought each team on boxes 1 and 2 at level 65. They are far weaker than a person, so the figures only compare rows. For scale, the same players won about 27 percent against Cyrus 2.

| Six used | Blades won | Minds won |
|---|---:|---:|
| The best six against that team alone | 31 of 120 | 26 of 120 |
| One six chosen to face both | 20 of 120 | 17 of 120 |
| All fights | 51 of 240 | 43 of 240 |

The two are about even. The fight is harder than Cyrus 2 mainly because one six has to cover both teams. Dialga makes over a third of Blades' knockouts. The full scorer has read neither team, and as the fight list stands it would read Blades alone.

Softening dials, untested: Dialga's and Palkia's Leftovers for a plain type item first, then either Life Orb.

Tried and dropped: Taunt on Tapu Fini, which the AI repeats for turns on end; Ice Beam on Tapu Fini, which made Minds much the harder team; Aqua Ring on Tapu Fini, harder again; and holding Gyarados back until last, which Ian did not want, so the AI may send him earlier.

## How it works

- `scripts_distortion_world_b7f.s` asks a new script command, `GetHiddenTeam`, for 0 or 1 and starts the battle against one of two trainers.
- The command reads the half of the player's ID that the game never shows. It is rolled once at the start of a save, so the save layout is unchanged and saves already in progress work.
- Blades is the trainer Cyrus 3 always was. Minds is `TRAINER_GALACTIC_BOSS_CYRUS_DISTORTION_WORLD_MINDS`, in vanilla's unused trainer slot 833.
- Name, class, battle lines and flags are the same on both, and Dusknoir's gender is set, because an unset one is worked out from the trainer's number and could differ.
- `fights.json` keeps both under `cyrus_3`, and its `hidden` field names them. The OxiDex shows both. OxiDex Live shows both until a Pokemon only the real team has comes out, even though it knows the trainer from turn 1.

## Moves off their lists

Moves no Oxide list gave went on the first stage's egg list and into `learnrewrite.IAN_EGG_MOVES`, by the egg-list rule (Ian, 2026-10-29); the player never reaches an egg list.

| Line | Moves added |
|---|---|
| Duskull | Poltergeist |
| Charcadet | Poltergeist, Aura Sphere, Nasty Plot |
| Tapu Bulu | Close Combat |
| Palkia | Roar |
| Tapu Fini | Scald, Draining Kiss, Leech Seed |

## Checks

| Check | Result |
|---|---|
| Self-playing test kit, `cyrus3/lead` | six turns against Dusknoir read the same on both teams, word for word and hit for hit, over 4 seeds |
| Self-playing test kit, `cyrus3/blades` and `cyrus3/minds` | each team brings its own six and none of the other's; the AI used every setup and status move |
| Trainer lint, and every move against the OxiDex's lists | no findings |
| test_companion, test_alpha, test_trainers | 47 of 47, 29 of 29, 45 of 45 |
| The gate, `integrate.sh --verify-only` | everything passed but the commit guard test, which fails the same way on `oxide` in this cloud container |
| test_b1's boss levels, test_learnrewrite's egg list check | passed, run on their own |
| The rest of test_b1 and test_learnrewrite, test_plfixes, the base-ROM checks | need the PC's reference files; they run at the landing |
| The once-per-save pick | read in the code and built, not played: the test kit starts battles without the map script |
