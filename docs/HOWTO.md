# How to make common changes

Checklists of every place that has to change. After any of these, update the docs
(see "Keeping the docs current" in [CLAUDE.md](../CLAUDE.md)).

## Add a new move block (effect)

1. `core/moves.py`: add one `addBlock(id, name, color, settings, points, describe)` call.
   Use `numberSetting(low, high)` or `choiceSetting(choices, labels)` for settings.
2. `core/battle.py`: write a `doX(battle, i, block, event)` function, add it to `BLOCK_ACTIONS`,
   and if it isn't always useful add a rule in `Battle.blockIsUseful`. If it's a status, handle it
   in `Battle.startTurn`, `Battle.turnPreview` (if it changes HP or skips the turn), `Battle.stat`,
   `statusLabel` and `describeStatus`.
3. `ui/fight.py`: show it in `playEvent` / `logEvent` (fights skip unknown blocks, so this is
   needed for it to look right, not to work).
4. Nothing to do in the Move Creator — it builds itself from `BLOCKS`.
5. Update the block table in `docs/DATA.md`.

## Add a new look part (e.g. a new accessory)

1. `core/character.py`: add the options list (first item = plain), add the style key and color
   key to `PLAIN_LOOK`, pick it in `randomLook()` and its color in `randomColors()`. Add it to any
   `PRESETS` that should use it.
2. `ui/drawing.py`: draw it in `drawFighter`.
3. `ui/customize.py`: add rows to the right tab in `TABS`; add the color key to `COLOR_OF`; add a
   `TILE_ZOOM` entry if it needs a new zoom; add nice names to `OPTION_NAMES` if needed.
4. No save upgrade needed: `fromDict` fills new look keys from `PLAIN_LOOK`.
5. Update the look table in `docs/DATA.md`.

## Add a new option to an existing look part

Append it to the list in `core/character.py` and draw it in `ui/drawing.py`. Add it to
`OPTION_NAMES` in `ui/customize.py` if `capitalize()` doesn't name it well.

## Change the save format

1. `core/save.py`: add 1 to `SAVE_VERSION`, write `upgradeToVersionN(data)` that changes the
   old data in place, add it to `UPGRADES`.
2. `core/character.py`: update `toDict` / `fromDict` (with `data.get(key, default)` for safety).
3. Update the save section and version table in `docs/DATA.md`.

## Add a new stat

Touches a lot: `Character.__init__`/`stats`/`train`/`powerLevel`/`displayStats`/`toDict`/`fromDict`,
`STAT_NAMES`, `ATTRIBUTE_CHOICES`, `attributeNames` (`core/character.py`); a save upgrade
(`core/save.py`, plus the stat list in `upgradeToVersion4` if relevant); the fighter snapshot and any
use in `core/battle.py` (`battleFighter`, `Battle.stat`); `STATS` in `ui/app.py`; `STAT_COLORS` in `ui/theme.py`.

## Build a real game mode (Adventure / PvP / Campaign)

Replace the `ComingSoonScreen` subclass in `ui/<mode>.py` with a class that takes
`(parent, onBack)`, builds its widgets into `self.frame`, and cancels its own `after()` timers
when `self.frame` is destroyed. Game logic for the mode goes in a new `core/<mode>.py` with no
Tk imports. If it needs the roster, pass `characters` / `players` in from `ui/app.py`
(`showMode` currently passes only `parent` and `onBack`) and call back into `app` to save.

For player-controlled battles (Adventure), drive a `core.battle.Battle` yourself:

```python
battle = Battle(hero, enemy, startHP=[heroHP, None], maxTurns=None)
while not battle.isOver():
    side = battle.whoseTurn()
    if side == 0:
        actions = battle.availableActions(0)   # [] means frozen/burned out: pass None
        action = playerPicks(actions) if actions else None
    else:
        action = battle.chooseAction(1)
    event = battle.takeTurn(side, action)      # same event shape ui/fight.py plays
heroHP = battle.result()["hp"][0]
```

To add a new action kind: list it in `Battle.availableActions`, do it in `Battle.doAction` with a
new event `kind`, and log it in `ui/fight.py` `logEvent`.

## Tune balance

- Fight/battle numbers: constants at the top of `core/battle.py`.
- XP, levels, budget, slots: constants at the top of `core/leveling.py`.
- Block costs and limits: `addBlock` calls and constants in `core/moves.py`.

## Test something without the window

`core/` has no Tk, so it can be driven from a script. **Never touch the real `save_data.json`:**
always pass `saveFile=` to `saveGame` / `loadGame` with a path in a temp directory.
Monkeypatching `core.save.SAVE_FILE` is **not enough** — the default argument was already
captured when the function was defined.

```python
import tempfile, os
from core.character import Character
from core.fight import simulateFight
from core.save import saveGame, loadGame

a, b = Character("A"), Character("B")
a.stats(); b.stats()
print(simulateFight(a, b)["winner"])

path = os.path.join(tempfile.mkdtemp(), "save.json")
saveGame({"A": a, "B": b}, [], [], saveFile=path)
print(loadGame(saveFile=path))
```
