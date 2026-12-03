# Fighting Game v2

A Tkinter desktop fighting game: create fighters, customize their look, train them, build
special moves from effect blocks, level up, and watch auto-simulated fights.

Run it: `python3 FightingGame.py` (Python 3, standard library only).

## Read these first

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — what every file does and how they connect
- [docs/DATA.md](docs/DATA.md) — shapes of fighters, looks, moves, fight events and the save file
- [docs/HOWTO.md](docs/HOWTO.md) — checklists for common changes (new block, new look part, save format, game mode)

## Layout in one breath

`core/` is game rules with **no Tkinter** (character, moves, battle, fight, leveling, players, save).
`ui/` is windows and screens that use `core/`. `ui/app.py` holds the global state and saves via
`refreshAll()`. Battle rules run one turn at a time in `core/battle.py`; Characters-screen fights are
simulated up front with it in `core/fight.py` and replayed as animation in `ui/fight.py`. Adventure
mode's rules are in `core/adventure.py`, its maps are JSON files in `data/areas/`, and its screen is
`ui/adventure.py`. Enemies are data in `data/enemies.json` (loaded by `core/enemies.py`) and stand on
the map as NPCs listed in each area file; each fighter has to beat each NPC themselves.
Adventure battles and duels are simulated too (`simulateFight` from the fighters' adventure HP) and
replayed by `BattleWindow` / `DuelWindow` in `ui/battle.py`, which are `FightWindow`s.

## Rules

- **Never touch the real `save_data.json`.** Scripts and tests must pass `saveFile=` pointing at a
  temp path (patching `core.save.SAVE_FILE` does not work — see docs/HOWTO.md).
- Keep `core/` free of `tkinter` and `ui` imports.
- Old saves must keep loading: new saved fields need a default in `fromDict` and, if the format
  changes, a new step in `core/save.py` `UPGRADES`.
- Match the existing style: camelCase names, short plain-English comments above code.

## Keeping the docs current

The docs are only useful if they match the code. **Whenever you change code, update the docs
in the same change** before you finish:

- Added, removed, renamed or moved a file, class or important function → `docs/ARCHITECTURE.md`
- Changed a dict shape, saved field, block, look option, or save version → `docs/DATA.md`
- Changed the steps needed to add/extend something → `docs/HOWTO.md`
- Changed a rule above or how to run the game → this file

Keep docs at the level of "what lives where and how it connects" — don't copy code or line
numbers into them, they go stale. If a doc and the code disagree, the code wins: fix the doc.

A Stop hook (`.claude/hooks/check_docs.py`) reminds you if `.py` files changed but no docs did.
If the change truly needs no doc update (e.g. a bug fix inside a function), say so and finish.
