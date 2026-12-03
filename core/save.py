import json
import os

from core.adventure import Adventure
from core.character import Character, UNASSIGNED
from core.leveling import startingLevel
from core.moves import convertOldMove, movePoints

# The save sits next to FightingGame.py
SAVE_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "save_data.json")

# The version of the save format this game writes. Saves from before versions were added count as 1
SAVE_VERSION = 7


# Raised when the save can't be read. By then the broken file has been renamed to brokenFile
class SaveFileError(Exception):
    def __init__(self, error, brokenFile):
        super().__init__(str(error))
        self.brokenFile = brokenFile


# ---------- upgrading old saves ----------

# Each step upgrades the save data by one version. To change the save format, add 1 to
# SAVE_VERSION, write a step that turns the old version into the new one and add it to UPGRADES

# Version 2 added the list of players and gave every fighter an owner
def upgradeToVersion2(data):
    data["players"] = []
    for characterData in data["characters"]:
        characterData.setdefault("owner", UNASSIGNED)

# Version 3 built special moves out of effect blocks. Old {name, type, bonus} moves become
# a one block move that is just as strong
def upgradeToVersion3(data):
    for characterData in data["characters"]:
        characterData["specialMoves"] = [convertOldMove(move) for move in characterData.get("specialMoves", [])]

# Version 4 added levels. Fighters start at a level that fits how strong they already are,
# with no stat points to spend since their stats already show their training. Moves they
# already have are kept, even if they're over their level's move slots or budget
def upgradeToVersion4(data):
    for characterData in data["characters"]:
        power = sum(characterData.get(stat, 1) for stat in ("health", "strength", "speed", "mana", "battleIQ", "defense"))
        power += sum(movePoints(move) for move in characterData.get("specialMoves", []))
        characterData["level"], characterData["xp"] = startingLevel(power)
        characterData["statPoints"] = 0

# Version 5 added Adventure mode. Older saves have no adventure going on
def upgradeToVersion5(data):
    data["adventure"] = None

# Version 6 added wild battles, so adventure fighters keep their mana between battles too.
# Fighters already on an adventure start with none
def upgradeToVersion6(data):
    if data.get("adventure"):
        for member in data["adventure"].get("members", []):
            member.setdefault("mp", 0)

# Version 7 swapped random wild battles for NPCs that each fighter has to beat. Fighters already
# on an adventure haven't beaten any yet
def upgradeToVersion7(data):
    if data.get("adventure"):
        for member in data["adventure"].get("members", []):
            member.setdefault("beaten", [])

# version a save is at -> the step that upgrades it to the next version
UPGRADES = {
    1: upgradeToVersion2,
    2: upgradeToVersion3,
    3: upgradeToVersion4,
    4: upgradeToVersion5,
    5: upgradeToVersion6,
    6: upgradeToVersion7,
}

# Runs the upgrade steps one at a time until the save data is at SAVE_VERSION
def upgradeSave(data):
    if not isinstance(data, dict):
        raise ValueError("the save isn't a JSON object")
    version = data.get("version", 1)
    if not isinstance(version, int) or version < 1:
        raise ValueError(f"unknown save version {version!r}")
    if version > SAVE_VERSION:
        raise ValueError(f"the save is from a newer version of the game (save version {version})")
    while version < SAVE_VERSION:
        UPGRADES[version](data)
        version += 1
        data["version"] = version
    return data


# ---------- saving and loading ----------

# adventure is the Adventure being played, or None
def saveGame(characters, players, history, adventure=None, saveFile=SAVE_FILE):
    data = {
        "version": SAVE_VERSION,
        "players": players,
        "characters": [character.toDict() for character in characters.values()],
        "history": history,
        "adventure": adventure.toDict() if adventure else None,
    }
    # write to a temporary file first so a crash can't leave a half-written save
    tempFile = saveFile + ".tmp"
    with open(tempFile, "w") as file:
        json.dump(data, file, indent=2)
    os.replace(tempFile, saveFile)

# Returns (characters, players, history, adventure). No save yet means an empty game.
# adventure is None if there isn't one going on
def loadGame(saveFile=SAVE_FILE):
    if not os.path.exists(saveFile):
        return {}, [], [], None
    try:
        with open(saveFile) as file:
            data = upgradeSave(json.load(file))
        characters = {}
        for characterData in data["characters"]:
            character = Character.fromDict(characterData)
            characters[character.name] = character
        players = list(data["players"])
        # every owner should be on the player list, even if the save was edited by hand
        for character in characters.values():
            if character.owner != UNASSIGNED and character.owner not in players:
                players.append(character.owner)
        history = list(data.get("history", []))
        adventure = loadAdventure(data.get("adventure"), characters, players)
    except (ValueError, KeyError, TypeError) as error:
        # move the broken save out of the way so the next save doesn't overwrite it
        brokenFile = saveFile.replace(".json", "_broken.json")
        os.replace(saveFile, brokenFile)
        raise SaveFileError(error, brokenFile)
    return characters, players, history, adventure

# The saved adventure, or None. If its area file is gone or broken, only the adventure is
# dropped, not the whole save. Fighters deleted since it was saved are left out
def loadAdventure(adventureData, characters, players):
    if not adventureData:
        return None
    try:
        adventure = Adventure.fromDict(adventureData)
    except (ValueError, KeyError, TypeError):
        return None
    if not adventure.sync(characters, players):
        return None
    return adventure
