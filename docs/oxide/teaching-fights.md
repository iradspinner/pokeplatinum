# The nine teaching fights

Ian asked on 2026-12-26 for early fights that teach how to plan one: priority, PP, pivoting, baiting. He read three drafts and picked "Build all nine" on 2026-12-27. The page he picked from, with each fight's idea and how the player gets through it: <https://claude.ai/artifact/XRvjG9xUnoNuzV9R6BPTL5>. They wait on `claude/project-thread-4qz96b` for the first patch after the alpha run.

| Trainer | Place | What it teaches | AI flags |
|---|---|---|---|
| Youngster Sebastian | Route 203 | Counter, Mirror Coat and Disable punish the obvious attack | the usual three |
| Camper Curtis | Oreburgh Gate | four Pokemon that each lean on one type, so an immune Pokemon moves the fight along | the usual three |
| Worker Mason | Oreburgh Mine | Carbink has Stone Edge and nothing else, five times | the usual three |
| Lass Samantha | Route 204 | Miltank and Gligar heal only while they are the slower one | the usual three |
| The grunt at the door | Valley Windworks | Endeavor from a level 5 Rattata, and priority | Basic, Evaluate Attack, Prioritize Extremes |
| The first grunt | Floaroma Meadow | Sucker Punch if the player attacks, Pursuit if they leave | Basic, Evaluate Attack, Risky, Prioritize Extremes |
| The grunt inside | Valley Windworks | Overheat, Leaf Storm and Superpower weaken their own user | the usual three |
| Fisherman Joseph | Route 205 | Azumarill and Goldeen drink the attacks his Water types invite | the usual three |
| Fisherman Andrew | Route 205 | a harmless Magikarp invites set-up, and Quagsire ignores it | the usual three |

The usual three are Basic, Evaluate Attack and Expert. The two grunts without Expert need it off: with it, Rattata does not open with Endeavor and nobody uses Sucker Punch.

School Kid Milo on Route 202 has new words only.

## Ian's rules for a fight like these

- It is on a trainer the player has to fight. An optional one means "you need to have studied for this".
- The trick has to pay, so that a player who can walk through a normal Pokemon game looks for another way.
- A trainer's words are chatter, as in the rest of the game. A tidy line that sums up the fight reads as "AI writing", so most of these trainers keep the lines they had.

## What it cost

The teams they replace held 22 Pokemon no other trainer uses. Ian let them go for now (2026-12-27); the tracker's Scheduled entry for the review of the regular trainers names them.

## How they were checked

Each trainer was met and beaten in the game itself from made saves (`savemaker.roads` over the crossings from Route 202 to Eterna Forest, and the two scenes with grunts at the Windworks door and in Floaroma Meadow), and every new line was read on screen.

Then each of the nine was played from start to finish in the self-playing kit, 16 random sixes a fight for each of two kinds of player, 288 battles in all. The numbers are Pokemon the player lost, with the replaced teams played the same way beside them. One player always uses the strongest attack; the other switches on matchups. Neither knows a trick, and the kit sends in the next Pokemon in party order after a faint, so a person should do better.

| Trainer | Strongest attack: old, new | Switches: old, new |
|---|---|---|
| Sebastian | 1.3, 1.3 | 0.2, 0.5 |
| Curtis | 1.5, 1.9 | 0.0, 1.2 |
| Mason | 0.5, 1.5 | 0.4, 0.4 |
| Samantha | 0.7, 2.1 | 0.1, 0.1 |
| Meadow, first grunt | 0.6, 2.2 | 0.1, 0.7 |
| Windworks, at the door | 0.7, 2.6 | 0.3, 1.3 |
| Windworks, inside | 0.9, 1.4 | 0.1, 0.2 |
| Joseph | 0.1, 1.7 | 0.0, 1.0 |
| Andrew | 1.3, 2.0 | 0.4, 0.4 |
| All nine | 7.6, 16.8 | 1.7, 5.7 |

285 of the 288 were won. The three losses were all to Curtis, by two of the 16 sixes: one lost four Pokemon to Elekid's Thunder Punch, the other put Rhyhorn, Scorbunny and Krabby in front of Phanpy and had nothing healthy left for Drifloon. With Shock Wave and Charge Beam on Elekid and no Thunder Punch, the same sixes lost 1.2 and 0.4 Pokemon to Curtis instead of 1.9 and 1.2, and one of the 32 fights. Whether to make that change is Ian's.

The stretch from Roark to Gardenia was also played as a run, with one box and no second chances, ten times each way: the twelve single battles from Samantha to Andrew. The player who switches got through five times in ten with the old teams and five with the new, and lost 4.3 Pokemon to these six trainers where the old ones cost 0.4. The player who never switches got through once with the old teams and never with the new.

The kit logs one failed assertion after some of Mason's battles, with the old team too. It comes from the test save, whose player has no name, when a Pokemon evolves after the battle.

The scripts and every battle's transcript are in the project files, `reports/teaching-fights/built/`.
