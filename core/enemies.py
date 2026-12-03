# Enemies for Adventure NPCs. Enemies are data: data/enemies.json lists each one's name, look,
# stats at the bottom of their level range, the levels they come in and their special moves
# (built from blocks, like a fighter's). makeEnemy turns one into a Character at a level, so a
# Battle can use it like any other fighter. Which NPCs stand where (and at what level) is in each
# area file.
import json
import os

from core.character import Character, PLAIN_LOOK, STAT_NAMES
from core.moves import makeBlock, makeMove

# ---------- settings ----------

# Each level above the bottom of an enemy's level range adds this much to every stat.
# With six stats that's 3 points a level, the same as a fighter gets for levelling up
STATS_PER_LEVEL = 0.5

# The enemy file lives in data, next to core/
ENEMIES_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "enemies.json")


# ---------- loading ----------

# Reads the enemy file and returns {enemy id: enemy}. Each enemy is
# {id, name, rare, levels: (low, high), stats: {stat: value}, look, moves}.
# Raises ValueError if the file is missing or wrong
def loadEnemies(enemiesFile=ENEMIES_FILE):
    try:
        with open(enemiesFile) as file:
            data = json.load(file)
    except OSError:
        raise ValueError("there's no enemies file (data/enemies.json)")
    except json.JSONDecodeError as error:
        raise ValueError(f"data/enemies.json isn't valid JSON ({error})")
    enemiesData = data.get("enemies") if isinstance(data, dict) else None
    if not isinstance(enemiesData, dict) or not enemiesData:
        raise ValueError("data/enemies.json needs an \"enemies\" section")
    return {enemyId: readEnemy(enemyId, enemyData) for enemyId, enemyData in enemiesData.items()}

# Checks one enemy from the file and fills in anything left out
def readEnemy(enemyId, data):
    if not isinstance(data, dict):
        raise ValueError(f"enemy '{enemyId}' should be an object")
    levels = data.get("levels", [1, 1])
    if not (isinstance(levels, list) and len(levels) == 2 and all(isinstance(n, int) for n in levels)
            and 1 <= levels[0] <= levels[1]):
        raise ValueError(f"enemy '{enemyId}' needs levels like [1, 3]")

    # stats left out start at 1, like a new fighter's
    stats = {stat: 1 for stat in STAT_NAMES}
    for stat, value in data.get("stats", {}).items():
        if stat not in STAT_NAMES:
            raise ValueError(f"enemy '{enemyId}' has an unknown stat '{stat}'")
        if not isinstance(value, int) or value < 1:
            raise ValueError(f"enemy '{enemyId}' {stat} should be a whole number of at least 1")
        stats[stat] = value

    # look parts left out are plain
    look = dict(PLAIN_LOOK)
    for key, value in data.get("look", {}).items():
        if key not in PLAIN_LOOK:
            raise ValueError(f"enemy '{enemyId}' has an unknown look part '{key}'")
        look[key] = value

    moves = []
    for moveData in data.get("moves", []):
        try:
            blocks = [makeBlock(**block) for block in moveData["blocks"]]
            moves.append(makeMove(moveData["name"], blocks))
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"enemy '{enemyId}' has a broken move ({error})")

    return {
        "id": enemyId,
        "name": data.get("name", enemyId.capitalize()),
        "rare": bool(data.get("rare", False)),
        "levels": tuple(levels),
        "stats": stats,
        "look": look,
        "moves": moves,
    }


# ---------- making an enemy to fight ----------

# The enemy as a Character at this level. It isn't on the roster; it only exists for one battle
def makeEnemy(enemy, level):
    character = Character(enemy["name"])
    extra = int((level - enemy["levels"][0]) * STATS_PER_LEVEL)
    for stat, value in enemy["stats"].items():
        setattr(character, stat, value + max(0, extra))
    character.level = level
    character.look = dict(enemy["look"])
    character.specialMoves = [makeMove(move["name"], [dict(block) for block in move["blocks"]]) for move in enemy["moves"]]
    return character
