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
   customize.py    adventure.py / pvp.py /        fight.py      leveling.py
   movecreator.py  campaign.py → comingsoon.py    players.py    save.py
   players.py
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
| `fight.py` | The turn-based fight simulation. Works out the **whole fight up front** and returns a list of events | `simulateFight`, `maxMana`, `manaGain`, `dodgeChance`, `critChance`, `statusLabel`, `describeStatus`, tuning constants at the top |
| `leveling.py` | All level/XP math and tuning numbers. Only `awardFightXP` changes fighters | `xpToNextLevel`, `moveBudget`, `moveSlots`, `nextSlotLevel`, `fightXP`, `awardFightXP`, `describeRewards`, `startingLevel` |
| `players.py` | Player (owner) list: add / rename / remove, name validation | `addPlayer`, `renamePlayer`, `removePlayer`, `ownerChoices`, `fighterCount` |
| `save.py` | JSON save/load, versioned upgrades of old saves, broken-save handling | `SAVE_FILE`, `SAVE_VERSION`, `UPGRADES`, `saveGame`, `loadGame`, `SaveFileError` |

Import graph inside core: `moves` ← `leveling` (none) ← `character` (imports `moves`, `leveling`)
← `players`, `save`. `fight` imports only `moves`.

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
- **Fights**: `simulateFight(c1, c2)` copies both fighters into plain dicts, then loops turns until
  a KO or `MAX_ROUNDS`. Speed decides who acts each turn. Each turn: statuses tick (burn damage,
  freeze), mana regenerates, maybe a special move is used (`chooseMove`, `MOVE_CHANCE`), otherwise
  a basic attack. Battle IQ drives dodge and crit chance; defense softens damage; shields absorb.
  Each block effect maps to a function in `blockActions`. **Unknown blocks are skipped.**
- **Rewards**: after a fight `awardFightXP` gives win/draw/loss XP (+ upset bonus) to both fighters.

## ui/ — windows and screens

| File | What it is |
|---|---|
| `app.py` | Builds the root window, holds the **global state** (`characters`, `players`, `history`, `selectedName`), swaps screens (`showScreen`, `showMenu`, `showMode`), and builds the big **Characters screen** (roster, fighter card, fight panel, train-everyone, history). |
| `menu.py` | `MainMenu`: title, two top fighters on a stage, mode buttons. |
| `comingsoon.py` | `ComingSoonScreen`: placeholder used by modes not built yet. |
| `adventure.py`, `pvp.py`, `campaign.py` | Game-mode screens. Currently all `ComingSoonScreen` subclasses. |
| `fight.py` | `FightWindow` (Toplevel): runs `simulateFight`, then **plays the events back** as an animation driven by a generator (`playFight` yields millisecond delays, `step` schedules the next frame). Records the result and awards XP when finished, skipped or closed. |
| `customize.py` | `CustomizeWindow` (Toplevel): edit a fighter's look with tabs of picture tiles and color swatches, presets, randomize, undo/redo. Layout is driven by the `TABS` table. |
| `movecreator.py` | `MoveCreatorWindow` (Toplevel): build/edit a special move from blocks. **Built entirely from `core.moves.BLOCKS`**, so new blocks appear automatically. |
| `players.py` | `PlayersWindow` (Toplevel): add/rename/remove players. |
| `theme.py` | Color and font constants, ttk styles (`setupStyles`), widget helpers `panel`, `label`, `entry`, `textBox`, `setText`. |
| `drawing.py` | Color helpers (`mix`, `darker`, `lighter`, `readable`), `drawArena`, and `drawFighter` — draws a fighter on any canvas from their `look` dict, in a pose (`stand`, `punch`, `hit`, `win`, `down`). |

### Screens vs windows

- **Screens** fill the main window. `showScreen(makeScreen)` destroys the old frame and grids the
  new one. A game mode is a class `ScreenClass(parent, onBack)` exposing `.frame`; open it with
  `showMode(ScreenClass)`. A screen must stop its own `after()` animations when its frame is
  destroyed (the Characters screen binds `<Destroy>` to cancel the portrait animation).
- **Windows** are `tk.Toplevel` pop-ups (fight, customize, move creator, players). They edit
  copies and only write to the `Character` on Save, then call their callback.

### The Characters screen (`ui/app.py`)

Its widgets are module-level globals assigned in `buildCharactersScreen`, because the callback
functions above it use them. It is rebuilt every time you open it.

`refreshAll()` is the single "something changed" function: it updates counts, player dropdowns,
roster, fighter card, fight choices and history, **then saves the game**. Any handler that changes
state should call `refreshAll()`.

At startup `run()` builds the Characters screen once (hidden) just to size the window, then shows
the menu.

### Saving

- The game saves on every `refreshAll()` and after each fight (`onFightFinished`). If the fight
  window outlived the Characters screen, `onFightFinished` saves directly.
- `saveGame` writes to `save_data.json.tmp` then `os.replace`s it, so a crash can't half-write.
- `loadGame` upgrades old saves step by step (`UPGRADES`). If the file can't be read it is renamed
  to `save_data_broken.json` and `SaveFileError` is raised; `app.load()` shows a warning and starts empty.

## Conventions

- Python 3, standard library only (Tkinter). No external packages.
- `camelCase` for functions, variables and dict keys; `UPPER_CASE` for constants; `PascalCase` classes.
- Comments are short, plain-English, and sit above the thing they describe.
- Tuning numbers live as constants at the top of their file (`core/fight.py`, `core/leveling.py`,
  `core/moves.py`).
- Validation functions return a problem string or `None` (`moveProblem`), or raise `ValueError`
  with a message that can be shown to the player as-is.
- Old save data is always kept working: new fields get defaults in `fromDict` and/or a save upgrade step.
