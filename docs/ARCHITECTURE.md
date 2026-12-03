# Architecture

How the pieces of Fighting Game v2 fit together. Data shapes (fighters, moves, fight
events, the save file) are in [DATA.md](DATA.md). Step-by-step recipes for common changes
are in [HOWTO.md](HOWTO.md).

## The big picture

A Tkinter desktop game. `python3 FightingGame.py` calls `ui.app.run()`.

```
FightingGame.py ──► ui/app.py  (main window, screens, global game state)
                       │
        ┌──────────────┼───────────────────────────────┐
        ▼              ▼                               ▼
   ui/ windows     ui/ screens                    core/ (game rules, no Tk)
   fight.py        menu.py                        character.py  moves.py
   battle.py       adventure.py                   battle.py     fight.py
   customize.py    pvp.py / campaign.py           leveling.py   players.py
   movecreator.py    → comingsoon.py              adventure.py  enemies.py
   players.py                                     save.py
                                                        │
                                                  data/areas/*.json (Adventure maps)
                                                  data/enemies.json (enemies for NPCs)
        │
        ▼
   ui/theme.py ──► ui/drawing.py   (colors, fonts, widget helpers, fighter art)
```

### Layer rules

- **`core/` never imports `tkinter` or anything from `ui/`.** It is pure game logic and can be
  run and tested without a window.
- **`ui/` imports from `core/`**, never the other way round.
- `ui/drawing.py` imports nothing from the project. `ui/theme.py` imports only `ui/drawing.py`.
- Windows in `ui/` don't touch the global game state directly. They get the objects they
  need plus an `onSave` / `onChange` / `onFinish` callback, and `ui/app.py` decides what to
  redraw and when to save.

## core/ — game rules

| File | What it owns | Key names |
|---|---|---|
| `character.py` | The `Character` class, its look (appearance) options, presets, training, XP/level-ups, saving moves onto a fighter, `toDict`/`fromDict` | `Character`, `PLAIN_LOOK`, `randomLook`, `randomColors`, `PRESETS`, `applyPreset`, `STAT_NAMES`, `UNASSIGNED`, `ATTRIBUTE_CHOICES`, `cleanAttribute` |
| `moves.py` | The **block registry**: what each effect block is, its settings, point cost and description. Building, validating and describing moves. Converting pre-block moves. Random move names | `BLOCKS`, `addBlock`, `makeBlock`, `makeMove`, `movePoints`, `moveCost`, `describeMove`, `moveProblem`, `convertOldMove`, `randomMoveName`, `MAX_BLOCKS`, `BASE_MANA_COST` |
| `battle.py` | **The battle rules**, one turn at a time. A `Battle` holds HP, mana, shields, statuses and defending for both sides; each turn the side whose turn it is acts with an action chosen from outside (player or AI). Duels use rounds instead: both sides pick, then `takeRound` plays them fastest first. Also what each block does (`BLOCK_ACTIONS`) and all battle tuning numbers | `Battle` (`whoseTurn`, `availableActions`, `takeTurn`, `chooseAction`, `takeRound`, `roundOrder`, `isOver`, `winner`, `result`), `BLOCK_ACTIONS`, `maxMana`, `manaGain`, `dodgeChance`, `critChance`, `runChance`, `statusLabel`, `describeStatus`, `HP_PER_HEALTH`, constants at the top |
| `fight.py` | The auto fight (Characters screen fights, Adventure battles and duels): runs a `Battle` with the AI on both sides, optionally from given starting HP/mana, and returns the **whole fight up front** | `simulateFight` |
| `leveling.py` | All level/XP math and tuning numbers. Only `awardFightXP` changes fighters | `xpToNextLevel`, `moveBudget`, `moveSlots`, `nextSlotLevel`, `fightXP`, `awardFightXP`, `describeRewards`, `startingLevel` |
| `players.py` | Player (owner) list: add / rename / remove, name validation | `addPlayer`, `renamePlayer`, `removePlayer`, `ownerChoices`, `fighterCount` |
| `adventure.py` | **Adventure mode rules**: loading map areas (tiles, start, NPCs, training spots) from `data/areas`, the `Adventure` state (who's in it, where they stand, their HP and mana, action points, which NPCs each has beaten, whose turn, day, log), moving, the action table (rest, train; training is stronger on a training spot), NPCs (who's in reach, fighting one, and what the result does to the fighter, first fight vs rematch), challenges and duels between players' fighters, end turn, keeping up with roster changes (`sync`), `toDict`/`fromDict`. All Adventure tuning numbers are at the top | `Adventure` (`start`, `move`, `moveChoices`, `availableActions`, `doAction`, `spotAt`, `spotUnder`, `npcs`, `npcAt`, `npcsInReach`, `npcProblem`, `fightNPC`, `finishBattle`, `hasBeaten`, `beatenCount`, `challengeTargets`, `challengeProblem`, `challenge`, `answerChallenge`, `finishDuel`, `endTurn`, `setHP`, `setMP`, `sync`), `ACTIONS`, `TILES`, `SPOT_NAMES`, `listAreas`, `loadArea`, `readNPCs`, `readSpots`, `maxHP`, `distance` |
| `enemies.py` | **Enemies** (what NPCs are): loading and checking `data/enemies.json`, and turning an enemy into a `Character` at a level for a `Battle`. Its tuning number is at the top | `loadEnemies`, `makeEnemy`, `STATS_PER_LEVEL` |
| `save.py` | JSON save/load, versioned upgrades of old saves, broken-save handling | `SAVE_FILE`, `SAVE_VERSION`, `UPGRADES`, `saveGame`, `loadGame`, `SaveFileError` |

Import graph inside core: `moves` ← `leveling` (none) ← `character` (imports `moves`, `leveling`)
← `players`. `battle` imports only `moves`; `fight` imports only `battle`. `enemies` imports
`character` and `moves`. `adventure` imports `battle`, `character`, `enemies` and `leveling`;
`save` imports `character` and `adventure`.

### How the systems connect

- **Stats** (`health`, `strength`, `speed`, `mana`, `battleIQ`, `defense`) live as attributes on
  `Character`. A new fighter rolls 1–20 random points spread across them (`Character.stats()`).
- **Power level** = sum of stats + `movePoints` of every special move. Used for roster ranking and
  for the upset bonus in fight XP.
- **Training** (`train` / `trainMany`) randomly adds 0–5 to one stat and gives `TRAINING_XP`.
- **XP & levels** (`gainXP`): each level gives `STAT_POINTS_PER_LEVEL` points spent with
  `spendStatPoints`. Level also sets the **move budget** (max points per move) and **move slots**.
- **Special moves** are a name plus an ordered list of effect blocks (see `core/moves.py`).
  `Character.moveProblem` / `saveMove` enforce name, block count, budget, free slot and unique name.
  Old fighters may be over budget or over slot count — they keep those moves.
- **Battles** (`core/battle.py`): `Battle(c1, c2, startHP, startMP, maxTurns, canRun)` copies both
  fighters into plain dicts (it never changes the `Character`), optionally starting with less than
  full HP. `whoseTurn()` picks who acts next (speed-weighted, one side per turn). That side picks
  from `availableActions(side)` — attack, each special move (with `affordable`), defend, run — and
  `takeTurn(side, action)` plays it: statuses tick (burn damage, freeze), mana regenerates, then the
  action happens, and an event comes back. Frozen/burned-out fighters get no actions and pass
  `None`. Battle IQ drives dodge and crit chance; defense softens damage; shields absorb; defending
  halves hits until your next turn; running ends the battle with no winner. Each block effect maps
  to a function in `BLOCK_ACTIONS`. **Unknown blocks are skipped.** `chooseAction(side)` is the AI:
  a useful affordable move `MOVE_CHANCE` of the time, otherwise a basic attack (never defends or runs).
- **Auto fights**: `simulateFight(c1, c2, startHP, startMP)` (`core/fight.py`) is a `Battle` with
  `chooseAction` on both sides, played to the end up front for `ui/fight.py` to animate. Every fight
  in the game is one of these; nothing uses player-picked turns right now (the run/defend/round
  rules in `Battle` are still there for later).
- **Rewards**: after a fight `awardFightXP` gives win/draw/loss XP (+ upset bonus) to both fighters.
- **Adventure** (`core/adventure.py`): a hot-seat map. Each player brings up to `MAX_TEAM_SIZE` of
  their fighters; everyone starts on the area's start tile at full HP. On a player's turn each of
  their fighters gets `ACTION_POINTS`; moving one tile costs the destination tile's `moveCost`
  (water and NPC tiles are blocked), and the other actions (rest, train) come from the `ACTIONS`
  table, each with a cost, an optional "why not" check, a function that does it and an optional
  button label. Training calls the fighter's own `trainMany`, so it really changes the `Character`:
  anywhere it's `FIELD_TRAINING_SESSIONS` of a random stat, and on a **training spot** it's
  `SPOT_TRAINING_SESSIONS` of that spot's stat (the button then says "Train speed"). Adventure HP and mana are kept per member, separate from the `Character`, so they
  last between turns and fights. After the last player in `turnOrder` ends their turn, the day goes
  up. `sync` drops fighters that were deleted or lost their owner and follows player renames;
  `ui/app.py` runs it on every save.
- **Areas** are JSON files in `data/areas/` (shape in DATA.md). The setup screen lists every file
  there, so adding an area is just adding a file. An area's `npcs` say which enemies stand where,
  at what level, and its `spots` where the training spots are and which stat each trains (default
  names in `SPOT_NAMES`).
- **NPCs** (no random encounters): each NPC is an enemy from `data/enemies.json` standing on its
  own tile at a fixed level. Nobody can walk onto it; a fighter on a tile next to it
  (`NPC_RANGE`) can `fightNPC` for `NPC_FIGHT_COST` AP. Beating NPCs is tracked **per fighter**
  (each member's `beaten` list, by `npcKey` = "area/npc id"), so every fighter has to beat each one
  themselves. `fightNPC` makes the enemy a `Character` with `makeEnemy` and returns an event with
  `battle`; the Adventure screen opens a `BattleWindow` (`ui/battle.py`), which simulates the
  fight from the fighter's adventure HP and mana and plays it back. Once it's watched, skipped or
  closed, `Adventure.finishBattle` handles the result:
  - **First fight** (not beaten yet): HP and mana go back on the member. A win gives `fightXP` +
    `gainXP` (so level-ups work like anywhere else) and marks the NPC beaten for that fighter; a
    loss (knockout or on points) moves the fighter to the nearest town with `KNOCKOUT_HP` of their
    HP and no action points left; a draw just keeps HP/mana.
  - **Rematch** (already beaten): practice. HP and mana don't change, a win gives `REMATCH_XP` of
    the usual XP, and losing does nothing.

  Enemies are throwaway `Character`s and never join the roster. NPCs whose enemy id isn't in
  `data/enemies.json` are left off the map (`Adventure.npcs`).
- **Duels** (players' fighters fighting each other): on your turn a fighter on or next to
  (`CHALLENGE_RANGE`) another player's fighter can `challenge` them for `CHALLENGE_COST` AP. The
  open challenge sits in `Adventure.challenged` (not saved) until the other player answers with
  `answerChallenge`. Refusing costs the rival up to `REFUSE_XP` (XP towards their next level, never
  a level) and pushes them a tile away (`pushBackSpot`). Accepting returns an event with `duel`, and
  the Adventure screen opens a `DuelWindow` (`ui/battle.py`), which simulates the fight from both
  fighters' adventure HP and mana and plays it back. `finishDuel` puts HP/mana back, gives the winner `fightXP`
  (upset bonus for beating someone stronger) and sends the loser to the nearest town like a lost
  NPC fight. Its `history` line goes into the app's fight history through the screen's `onFight`.

## ui/ — windows and screens

| File | What it is |
|---|---|
| `app.py` | Builds the root window, holds the **global state** (`characters`, `players`, `history`, `selectedName`, `adventure`), swaps screens (`showScreen`, `showMenu`, `showMode`, `showAdventure`), and builds the big **Characters screen** (roster, fighter card, fight panel, train-everyone, history). |
| `menu.py` | `MainMenu`: title, two top fighters on a stage, mode buttons. |
| `comingsoon.py` | `ComingSoonScreen`: placeholder used by modes not built yet. |
| `adventure.py` | `AdventureScreen`: with no adventure, the setup (pick an area, tick up to 3 fighters per player; warns if an area or the enemies file is broken); otherwise the map canvas (tiles and training spots drawn once, each spot with a dotted outline in its stat's color and a little picture in `drawSpot`; NPCs drawn with `drawFighter` with their level, on an orange ring if the selected fighter still has to beat them or a grey one with a ✓ if they have; fighters at a small size on a ring in their player's color; green dashed outlines where the selected fighter can move), a team list with HP bars and action-point dots, the selected fighter's HP/MP, NPCs beaten and action buttons (built from `core.adventure.ACTIONS`), End Turn / Quit, a "Bob's turn!" banner and the log. Every change goes through `handleEvent` / `onChange`, which saves. NPCs in reach get an orange outline and a Fight / Rematch button, and clicking one in reach fights it (`onFightClick`); the event's `battle` opens a `BattleWindow` (`startBattle`). Rivals in reach get a red outline and a Challenge button; `onChallengeClick` asks the other player (a yes/no box) and an accepted challenge opens a `DuelWindow` (`startDuel`). |
| `pvp.py`, `campaign.py` | Game-mode screens. Still `ComingSoonScreen` subclasses. |
| `fight.py` | `FightScene`: **all fight drawing and animation** — arena, health/mana bars, fighters with shields, statuses and a defending badge, and an animation for every battle event kind (`playEvent`), plus walk-in, intro, knockout, running away and final poses. Animations are generators that yield millisecond delays; `step` schedules the next frame. `FightWindow` (Toplevel) is a `FightScene` that runs `simulateFight` and plays the whole fight back, then records the result and awards XP when finished, skipped or closed. `buildWindow(result, title)` builds it around any finished fight, and `barTitles` / `playOpening` / `recordResult` are what Adventure fights change. |
| `battle.py` | Adventure fights, all simulated: `AdventureFightWindow` is a `FightWindow` that plays a fight worked out from the fighters' adventure HP and mana, keeps clicks out of the rest of the game until it's closed, and instead of the Characters-screen XP calls `onFinish(result)` once (when finished, skipped or closed), then logs the event's text and any level-up. `BattleWindow` is one for an NPC ("Slime blocks the way!", "A RARE ...!" or "REMATCH!", levels on the bars; `onFinish` runs `finishBattle`). `DuelWindow` is one for two players' fighters ("DUEL!", owners on the bars; `onFinish` runs `finishDuel`). |
| `customize.py` | `CustomizeWindow` (Toplevel): edit a fighter's look with tabs of picture tiles and color swatches, presets, randomize, undo/redo. Layout is driven by the `TABS` table. |
| `movecreator.py` | `MoveCreatorWindow` (Toplevel): build/edit a special move from blocks. **Built entirely from `core.moves.BLOCKS`**, so new blocks appear automatically. |
| `players.py` | `PlayersWindow` (Toplevel): add/rename/remove players. |
| `theme.py` | Color and font constants, ttk styles (`setupStyles`), widget helpers `panel`, `label`, `entry`, `textBox`, `setText`. |
| `drawing.py` | Color helpers (`mix`, `darker`, `lighter`, `readable`), `drawArena`, and `drawFighter` — draws a fighter on any canvas from their `look` dict, in a pose (`stand`, `punch`, `hit`, `win`, `down`). |

### Screens vs windows

- **Screens** fill the main window. `showScreen(makeScreen)` destroys the old frame and grids the
  new one. A game mode is a class `ScreenClass(parent, onBack)` exposing `.frame`; open it with
  `showMode(ScreenClass)`. Adventure needs more, so `showAdventure` also passes `characters`,
  `players`, the current `adventure`, `onAdventureChange(adventure)`, which stores it and saves, and
  `onAdventureFight(historyLine)`, which adds a duel to the fight history. A screen must stop its own `after()` animations when its frame is
  destroyed (the Characters screen binds `<Destroy>` to cancel the portrait animation).
- **Windows** are `tk.Toplevel` pop-ups (fight, battle, customize, move creator, players). They edit
  copies and only write to the `Character` on Save, then call their callback. The fight and battle
  windows share their drawing and animation through `FightScene` in `ui/fight.py`.

### The Characters screen (`ui/app.py`)

Its widgets are module-level globals assigned in `buildCharactersScreen`, because the callback
functions above it use them. It is rebuilt every time you open it.

`refreshAll()` is the single "something changed" function: it updates counts, player dropdowns,
roster, fighter card, fight choices and history, **then saves the game**. Any handler that changes
state should call `refreshAll()`.

At startup `run()` builds the Characters screen once (hidden) just to size the window, then shows
the menu.

### Saving

- The game saves on every `refreshAll()`, after each fight (`onFightFinished`) and after every
  Adventure move, action, challenge, duel, end turn or quit (`onAdventureChange`). If the fight window outlived the
  Characters screen, `onFightFinished` saves directly. `app.save()` syncs the adventure with the
  roster first, and ends it if nobody is left on it.
- `loadGame` drops only the adventure (not the whole save) if its area file is missing or broken.
- `saveGame` writes to `save_data.json.tmp` then `os.replace`s it, so a crash can't half-write.
- `loadGame` upgrades old saves step by step (`UPGRADES`). If the file can't be read it is renamed
  to `save_data_broken.json` and `SaveFileError` is raised; `app.load()` shows a warning and starts empty.

## Conventions

- Python 3, standard library only (Tkinter). No external packages.
- `camelCase` for functions, variables and dict keys; `UPPER_CASE` for constants; `PascalCase` classes.
- Comments are short, plain-English, and sit above the thing they describe.
- Tuning numbers live as constants at the top of their file (`core/battle.py`, `core/leveling.py`,
  `core/moves.py`, `core/adventure.py`, `core/enemies.py`).
- Validation functions return a problem string or `None` (`moveProblem`), or raise `ValueError`
  with a message that can be shown to the player as-is.
- Old save data is always kept working: new fields get defaults in `fromDict` and/or a save upgrade step.
