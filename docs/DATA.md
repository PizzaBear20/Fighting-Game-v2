# Data shapes

The dicts and objects passed around the game. If you change one of these, update this file
(and, for anything saved, bump the save version — see [HOWTO.md](HOWTO.md)).

## Global game state (`ui/app.py`)

| Name | Type | Meaning |
|---|---|---|
| `characters` | `dict[str, Character]` | Every fighter, keyed by name. Names are unique. |
| `players` | `list[str]` | Player names in the order they were added. |
| `history` | `list[str]` | Fight result sentences, oldest first. |
| `selectedName` | `str \| None` | Fighter shown on the fighter card. |
| `adventure` | `Adventure \| None` | The Adventure being played (see below), saved with the game. |

## `Character` (`core/character.py`)

| Attribute | Type | Notes |
|---|---|---|
| `name` | str | Max 16 chars (checked in `ui/app.py`). |
| `owner` | str | A name in `players`, or `UNASSIGNED` (`"Unassigned"`). |
| `health`, `strength`, `speed`, `mana`, `battleIQ`, `defense` | int | Start at 1 each + random points. |
| `specialMoves` | list of move dicts | See below. |
| `look` | dict | See below. |
| `level` | int | Starts at 1. |
| `xp` | int | XP towards the *next* level (not total). |
| `statPoints` | int | Unspent points from level ups. |

`toDict()` / `fromDict()` convert to and from the saved form (same keys as above).
`fromDict` fills defaults for fields older saves didn't have.

## Look dict

Every key in `PLAIN_LOOK`. Style keys hold one of the option strings from the matching list;
color keys hold a `"#rrggbb"` string.

| Style key | Options list | Color key |
|---|---|---|
| `build` | `BUILDS` | `bodyColor`, `skinColor` |
| `gloveStyle` | `GLOVES` | `gloveColor` |
| `face` | `FACES` | `eyeColor` |
| `faceGear` | `FACE_GEAR` | `faceGearColor` |
| `hairStyle` | `HAIR_STYLES` | `hairColor` |
| `facialHair` | `FACIAL_HAIR` | (uses `hairColor`) |
| `headwear` | `HEADWEAR` | `headwearColor` |
| `outfit` | `OUTFITS` | `outfitColor` |
| `pants` | `PANTS` | `pantsColor` |
| `shoes` | `SHOES` | `shoeColor` |
| `cape` | `CAPES` | `capeColor` |
| `aura` | `AURAS` | `auraColor` |

The first option in each list is the "plain" one. In presets, a color of `"skin"` means "same as
`skinColor`".

## Special move

```python
{"name": "Fire Punch", "blocks": [
    {"effect": "damage", "power": 6},
    {"effect": "burn", "power": 2, "turns": 3},
]}
```

Blocks run in order. Each block is `{"effect": <block id>, <setting>: <value>, ...}`.

| Block id | Settings (min–max) | Points | In a fight |
|---|---|---|---|
| `damage` | power 1–150 | power/3 | one dodgeable hit: strength + power |
| `multiHit` | hits 2–5, power 1–75 | hits·power/3 + (hits−2)·2 | `hits` undodgeable hits: 0.7·strength + power |
| `heal` | power 1–400 | power/8 | heal up to max HP (only chosen below 60% HP) |
| `shield` | power 1–300 | power/6 | absorbs damage (only chosen with no shield) |
| `burn` | power 1–30, turns 1–5 | power·turns/3 | status on enemy: damage each of their turns |
| `freeze` | turns 1–3 | turns·5 | status on enemy: they lose turns (stacks turns) |
| `buffStat` | stat, amount 1–30, turns 1–5 | amount·turns/3 | status on self: +amount to stat |
| `debuffStat` | stat, amount 1–30, turns 1–5 | amount·turns/3 | status on enemy: −amount to stat |

`stat` is one of `BUFF_STATS`: `strength`, `defense`, `speed`, `battleIQ`.
Move points = `max(1, round(sum of block points))`. Mana cost = `BASE_MANA_COST` (15) + points.
Source of truth for these numbers is `core/moves.py` — check there if they disagree.

## Battle result (`Battle.result()`, also what `core.fight.simulateFight` returns)

```python
{
  "fighters": [fighter, fighter],   # snapshot dicts, see below
  "events":   [event, ...],         # one per turn
  "winner":   0 | 1 | None,         # None = draw, or someone ran away
  "knockout": bool,
  "fled":     0 | 1 | None,         # the side that ran away
  "hp":       [p0, p1],             # HP left at the end (Adventure keeps this between battles)
  "mp":       [p0, p1],             # mana left at the end
}
```

Fighter snapshot: `name, maxHP, attack, defense, speed, battleIQ, mana, maxMP, moves, look, startHP, startMP`.
(`attack` is the character's `strength`; `maxHP` is `health * HP_PER_HEALTH`. `startHP` is full unless
the `Battle` was given `startHP`, and is kept between 1 and `maxHP`; `startMP` defaults to 0.)

Event (one turn, returned by `Battle.takeTurn`):

| Key | Meaning |
|---|---|
| `attacker` | 0 or 1 — whose turn it was |
| `kind` | `hit`, `crit`, `dodge`, `move`, `frozen`, `burnedOut`, `defend`, `run`, `runFailed` |
| `move` | the move dict used, or `None` |
| `hits` | list of `{damage, blocked, crit, dodged}` |
| `heal`, `shieldGain`, `burn` | amounts this turn |
| `applied` | statuses added: `{target, status}` |
| `ended` | statuses that ran out: `{target, status}` |
| `damage`, `blocked` | totals over `hits` |
| `hp`, `mp`, `shield`, `defending` | `[p0, p1]` after the turn |
| `statuses` | `[[status...], [status...]]` after the turn |

A status is a copy of the block that created it, with `turns` counting down.
Auto fights (`simulateFight`) never produce `defend`, `run` or `runFailed` — the AI doesn't pick them.
Every fight in the game (Adventure battles and duels too) is an auto fight right now, so these only
come from code that drives a `Battle` with its own picks. `Battle.takeRound([action0, action1])`
returns a list of these events, one per side that got to act, fastest first.

Action (from `Battle.availableActions(side)`, passed back to `takeTurn`):

| Key | Meaning |
|---|---|
| `kind` | `attack`, `move`, `defend` or `run` (`run` only if the battle `canRun`) |
| `name` | text for a button, e.g. the move's name |
| `cost`, `affordable` | mana cost, and whether they'll have that much once their turn starts |
| `move`, `index` | moves only: the move dict and its index in the fighter's moves |

`ui/fight.py` animates these events; it never changes fight results.

## Fight rewards (`core.leveling.awardFightXP`)

List of two `{name, xp, levelsGained, level}` dicts, one per fighter.

## Area file (`data/areas/<id>.json`)

```json
{
  "name": "Green Meadow",
  "description": "Shown on the Adventure setup screen.",
  "start": [6, 3],
  "legend": "just a note for people editing the file; the game ignores it",
  "rows": ["^^^^ff........~~", "..."],
  "spots": [
    {"stat": "speed", "at": [4, 3]},
    {"stat": "health", "at": [8, 5], "name": "Hot Spring"}
  ],
  "npcs": [
    {"id": "fieldSlime", "enemy": "slime", "level": 1, "at": [8, 3]},
    {"id": "dojoBandit", "enemy": "bandit", "level": 4, "at": [12, 4], "name": "Bandit Brawler"}
  ]
}
```

The file name (without `.json`) is the area's id, which is what the save stores. `rows` are all the
same length; each letter is a tile from `TILES` in `core/adventure.py`. `start` is `[x, y]` (column,
row, from the top-left) and must be a tile you can stand on. `npcs` (optional) are the enemies
standing on the map:

| Key | Meaning |
|---|---|
| `id` | different for every NPC in the file; fighters' `beaten` lists remember NPCs by it, so don't rename it once people have played |
| `enemy` | an enemy id from `data/enemies.json`. Unknown ids are left off the map |
| `at` | `[x, y]`, a tile you can stand on that isn't a town, the start tile or another NPC's tile |
| `level` | optional; the level it fights at (default: the bottom of the enemy's `levels`) |
| `name` | optional; what it's called instead of the enemy's name |

`spots` (optional) are the training spots. Standing on one and training gives
`SPOT_TRAINING_SESSIONS` sessions of its stat instead of one session of a random stat:

| Key | Meaning |
|---|---|
| `stat` | the stat it trains: `health`, `strength`, `speed`, `mana`, `battleIQ` or `defense` |
| `at` | `[x, y]`, a tile you can stand on that isn't an NPC's or another spot's tile |
| `name` | optional; defaults to the stat's name in `SPOT_NAMES` (e.g. "Running Track" for speed) |

An old `encounters` key (random wild enemies) is ignored. The old dojo letter `D` is gone, so an
area file that still uses it shows "unknown tile 'D'" on the setup screen; change it to `.`.

| Letter | Tile | Move cost | Notes |
|---|---|---|---|
| `.` | grass | 1 | |
| `f` | forest | 2 | |
| `^` | mountain | 3 | |
| `~` | water | blocked | |
| `T` | town | 1 | resting heals fully |

`loadArea` returns `{id, name, description, width, height, tiles, start, npcs, spots}` with
`tiles[y][x]` a tile type, `start` an `(x, y)` tuple, each NPC `{id, enemy, level, name, x, y}`
(`level` and `name` are `None` when the file leaves them out) and each spot `{stat, name, x, y}`.

## Enemy file (`data/enemies.json`)

```json
{
  "legend": "a note for people editing the file; the game ignores it",
  "enemies": {
    "slime": {
      "name": "Slime",
      "rare": false,
      "levels": [1, 3],
      "stats": {"health": 3, "strength": 2, "speed": 1, "mana": 2, "battleIQ": 1, "defense": 2},
      "look": {"build": "big", "bodyColor": "#4cd964", "face": "happy"},
      "moves": [{"name": "Goo Splash", "blocks": [{"effect": "damage", "power": 4}]}]
    }
  }
}
```

The key (`slime`) is the enemy's id, which area `npcs` use. `stats` are at the lowest level in
`levels`; stats left out are 1. `look` uses the Look dict keys (parts left out are plain). `moves`
are special moves in the usual shape (blocks are checked with `makeBlock`). `rare` only changes the
"A RARE ...!" text when the fight starts. `loadEnemies` returns `{id: {id, name, rare, levels, stats, look, moves}}`.

At a level, every stat is its base value + `(level − lowest level) × STATS_PER_LEVEL` (rounded down).
An NPC's level comes from the area file, so `levels` only gives its default level. `makeEnemy`
returns a `Character` (with `level` set) that only exists for one battle.

## Adventure (`core/adventure.py`)

`Adventure` attributes: `area` (the loaded area dict), `members` (list, below), `turnOrder` (player
names in turn order), `turnIndex` (whose turn), `day` (starts at 1), `log` (list of strings, newest last),
`challenged` (`{challenger, target}` while a challenge or duel is open, else `None`; never saved).

Member (one fighter on the adventure):

| Key | Meaning |
|---|---|
| `name` | the `Character`'s name |
| `player` | the player whose team they're on (follows the fighter's owner) |
| `x`, `y` | the tile they stand on |
| `hp` | adventure HP, kept between turns and battles (max is `health * HP_PER_HEALTH`, same as in a battle) |
| `mp` | adventure mana, kept between battles (max is `maxMana(mana)`); starts at 0 |
| `ap` | action points left this turn (0 when it isn't their player's turn) |
| `beaten` | the NPCs this fighter has beaten, as `"<area id>/<npc id>"`; starts empty |

Action (from `availableActions(name, characters)`): `{kind, name, cost, problem}` — `name` is the
button text (it can depend on where the fighter stands, like "Train speed"), and `problem` is
`None` if it can be done now, otherwise text to show.

Event (from `move` and `doAction`): `{kind, name, text, cost, ...}`. `kind` is `move`, `rest` or
`train`; `rest` adds `heal`, `train` adds `levelsGained` and `stat` (the spot's stat, or `None` for
random training off a spot). `text` is also added to the log.

NPC fight event (from `fightNPC(name, npcId)`): `{kind: "npcFight", name, text, cost, battle}` where
`battle` is `{npc, enemy, rare, rematch}`: `npc` is the NPC's id, `enemy` a `Character` from
`makeEnemy` (named and levelled for the NPC), and `rematch` is `True` if this fighter has beaten it
before. Any event with `battle` makes the screen play the fight.

Battle event (from `finishBattle(name, result, battle, characters)`, `battle` being the one above):
`{kind: "battle", name, text, outcome, xp, levelsGained, rematch}` with `outcome` `won`, `lost` or
`draw`.

Duel events (all have `kind, name, text`, and the text is logged):

| From | `kind` | Extra keys |
|---|---|---|
| `challenge(name, target)` | `challenge` | `target`, `cost` |
| `answerChallenge(True, characters)` | `accept` | `duel`: `{challenger, target}` — the screen opens the duel |
| `answerChallenge(False, characters)` | `refuse` | `challenger`, `xpLost`, `pushed` (bool) |
| `finishDuel(result, characters)` | `duel` | `winner`, `loser` (names, `None` on a draw), `xp`, `levelsGained`, `history` |

`result` for `finishDuel` is `Battle.result()` with the challenger on side 0. `history` is the fight
history line, like `"Zed has won the fight against Rex by knockout (Adventure duel)"`.

## Save file (`save_data.json`, version 7)

```json
{
  "version": 7,
  "players": ["Alice", "Bob"],
  "characters": [ <Character.toDict()>, ... ],
  "history": ["Zed has won the fight against Bob by knockout", ...],
  "adventure": null
}
```

`adventure` is `null` or `Adventure.toDict()`:
`{area: <area id>, members: [member, ...], turnOrder, turnIndex, day, log}` (last `LOG_LENGTH` lines).
Characters are only saved once, in `characters`; the adventure refers to them by name.

Version history (each has an upgrade step in `core/save.py`):

| Version | Change |
|---|---|
| 1 | No `version` key. No players/owners. Moves were `{name, type, bonus}`. |
| 2 | Added `players` and each fighter's `owner`. |
| 3 | Moves became `{name, blocks}` (`convertOldMove`). |
| 4 | Added `level`, `xp`, `statPoints` (`startingLevel` from power). |
| 5 | Added `adventure` (`null` for older saves). |
| 6 | Added `mp` to adventure members (0 for older saves). A battle in progress is never saved. |
| 7 | Random wild battles became NPCs: added `beaten` to adventure members (empty for older saves). |
