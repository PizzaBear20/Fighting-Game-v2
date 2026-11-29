# Adventure mode: a hot-seat map game. Each player brings up to MAX_TEAM_SIZE of their fighters
# onto a map of tiles. Players take turns; on your turn each of your fighters gets action points
# to move, train, rest or explore. A day passes once everyone has had a turn. Walking through
# grass or forest (or exploring there) can run into a wild enemy, and the screen then plays the
# battle. Fighters keep their HP and mana between turns and between battles. Every number for
# Adventure is at the top of this file.
#
# Maps ("areas") are JSON files in data/areas. Adding an area is just adding a file there.
# Wild enemies are in data/enemies.json (see core/enemies.py); each area says which live where.
import json
import os
import random

from core.battle import HP_PER_HEALTH, maxMana
from core.character import UNASSIGNED
from core.enemies import enemyLevel, loadEnemies, makeEnemy, pickEnemy
from core.leveling import fightXP

# ---------- settings ----------

# How many fighters each player can bring
MAX_TEAM_SIZE = 3

# Action points each fighter gets at the start of their player's turn
ACTION_POINTS = 3

# What each action costs in action points (moving costs the tile's moveCost below)
REST_COST = 1
TRAIN_COST = 2
EXPLORE_COST = 1

# Chance of meeting a wild enemy when stepping onto a tile that has them, and when exploring one
MOVE_ENCOUNTER_CHANCE = 0.15
EXPLORE_ENCOUNTER_CHANCE = 0.6

# A fighter knocked out by a wild enemy wakes up in the nearest town with this much of their max HP
KNOCKOUT_HP = 0.1

# Resting heals this much of a fighter's max HP. Resting in a town heals them fully
REST_HEAL = 0.25

# Training anywhere is one training session. On a dojo it's more sessions plus bonus XP
FIELD_TRAINING_SESSIONS = 1
DOJO_TRAINING_SESSIONS = 3
DOJO_BONUS_XP = 10

# Challenging another player's fighter to a duel costs this many action points. You have to be
# on their tile or next to it (this many tiles away at most)
CHALLENGE_COST = 2
CHALLENGE_RANGE = 1

# Refusing a challenge loses this much XP (never a level) and pushes the fighter back a tile
REFUSE_XP = 5

# How many log lines are kept in the save
LOG_LENGTH = 100

# Every kind of tile. moveCost is the action points it costs to step onto it (None = blocked).
# letter is what stands for it in an area file, and arrive is the log line for stepping onto it
TILES = {
    "grass": {"name": "Grass", "letter": ".", "moveCost": 1, "about": "Open fields.",
              "arrive": "walked across the grass"},
    "forest": {"name": "Forest", "letter": "f", "moveCost": 2, "about": "Thick trees. Costs 2 to walk into.",
               "arrive": "pushed into the forest"},
    "mountain": {"name": "Mountain", "letter": "^", "moveCost": 3, "about": "Steep and rocky. Costs 3 to climb.",
                 "arrive": "climbed the mountain"},
    "water": {"name": "Water", "letter": "~", "moveCost": None, "about": "Too deep to cross.",
              "arrive": "swam"},
    "town": {"name": "Town", "letter": "T", "moveCost": 1, "about": "Rest here to heal fully.",
             "arrive": "walked into town"},
    "dojo": {"name": "Dojo", "letter": "D", "moveCost": 1,
             "about": f"Train here for {DOJO_TRAINING_SESSIONS} sessions and +{DOJO_BONUS_XP} XP.",
             "arrive": "arrived at the dojo"},
}
TILE_BY_LETTER = {tile["letter"]: tileType for tileType, tile in TILES.items()}

# Area files live in data/areas, next to core/
AREAS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "areas")


# ---------- areas ----------

# The ids of every area file (the file name without .json), sorted
def listAreas(areasDir=AREAS_DIR):
    if not os.path.isdir(areasDir):
        return []
    return sorted(fileName[:-5] for fileName in os.listdir(areasDir) if fileName.endswith(".json"))

# Reads data/areas/<areaId>.json and returns {id, name, description, width, height, tiles, start,
# encounters}. tiles[y][x] is a tile type from TILES and start is (x, y). encounters is
# {tile type: {enemy id: weight}} for the tiles wild enemies live on. Raises ValueError if the file is wrong
def loadArea(areaId, areasDir=AREAS_DIR):
    path = os.path.join(areasDir, areaId + ".json")
    try:
        with open(path) as file:
            data = json.load(file)
    except OSError:
        raise ValueError(f"there's no area called '{areaId}'")
    except json.JSONDecodeError as error:
        raise ValueError(f"area '{areaId}' isn't valid JSON ({error})")

    rows = data.get("rows")
    if not isinstance(rows, list) or not rows or not all(isinstance(row, str) for row in rows):
        raise ValueError(f"area '{areaId}' needs a list of rows")
    width = len(rows[0])
    tiles = []
    for y, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(f"area '{areaId}' row {y + 1} is {len(row)} tiles long, not {width}")
        for letter in row:
            if letter not in TILE_BY_LETTER:
                raise ValueError(f"area '{areaId}' has an unknown tile '{letter}' in row {y + 1}")
        tiles.append([TILE_BY_LETTER[letter] for letter in row])

    area = {
        "id": areaId,
        "name": data.get("name", areaId.capitalize()),
        "description": data.get("description", ""),
        "width": width,
        "height": len(rows),
        "tiles": tiles,
    }
    start = data.get("start")
    if not (isinstance(start, list) and len(start) == 2 and all(isinstance(n, int) for n in start)):
        raise ValueError(f"area '{areaId}' needs a start tile like [3, 4]")
    area["start"] = tuple(start)
    if not inArea(area, *area["start"]) or TILES[tileAt(area, *area["start"])]["moveCost"] is None:
        raise ValueError(f"area '{areaId}' starts on a tile you can't stand on")

    # which wild enemies live on which tiles. Enemy ids that aren't in data/enemies.json are
    # skipped when an encounter is rolled, so a typo there can't break the map
    encounters = data.get("encounters", {})
    if not isinstance(encounters, dict):
        raise ValueError(f"area '{areaId}' encounters should be like {{\"grass\": {{\"slime\": 10}}}}")
    area["encounters"] = {}
    for tileType, table in encounters.items():
        if tileType not in TILES:
            raise ValueError(f"area '{areaId}' has encounters on an unknown tile '{tileType}'")
        if not isinstance(table, dict) or not all(isinstance(weight, int) and weight > 0 for weight in table.values()):
            raise ValueError(f"area '{areaId}' {tileType} encounters should be enemy ids with whole-number weights")
        area["encounters"][tileType] = dict(table)
    return area

def inArea(area, x, y):
    return 0 <= x < area["width"] and 0 <= y < area["height"]

def tileAt(area, x, y):
    return area["tiles"][y][x]


# ---------- the adventure ----------

# Each fighter in the adventure is a "member" dict: {name, player, x, y, hp, mp, ap}.
# name is the Character's name and player their owner. Methods that need the fighters
# themselves take the game's characters dict (name -> Character)
class Adventure:
    def __init__(self, area):
        self.area = area
        self.members = []
        self.turnOrder = []   # player names, in the order they take turns
        self.turnIndex = 0    # whose turn it is, as an index into turnOrder
        self.day = 1
        self.log = []
        self.enemies = None   # the wild enemies, loaded the first time someone might meet one
        # {challenger, target} while a challenge waits for an answer. Never saved: the answer
        # is asked for straight away
        self.challenged = None

    # Starts a new adventure. teams is {player: [fighter names]}, in turn order.
    # Raises ValueError if the teams can't play
    @staticmethod
    def start(area, teams, characters):
        adventure = Adventure(area)
        for player, names in teams.items():
            if not names:
                continue
            if len(names) > MAX_TEAM_SIZE:
                raise ValueError(f"{player} can bring at most {MAX_TEAM_SIZE} fighters")
            for name in names:
                if name not in characters or characters[name].owner != player:
                    raise ValueError(f"{name} isn't one of {player}'s fighters")
                x, y = area["start"]
                adventure.members.append({"name": name, "player": player, "x": x, "y": y,
                                          "hp": maxHP(characters[name]), "mp": 0, "ap": 0})
            adventure.turnOrder.append(player)
        if not adventure.turnOrder:
            raise ValueError("Pick at least one fighter to go on the adventure")
        adventure.addLog(f"The adventure in {area['name']} begins!")
        adventure.startTurn()
        return adventure

    # ---------- looking things up ----------

    def currentPlayer(self):
        return self.turnOrder[self.turnIndex]

    def member(self, name):
        for member in self.members:
            if member["name"] == name:
                return member
        return None

    def team(self, player):
        return [member for member in self.members if member["player"] == player]

    def membersAt(self, x, y):
        return [member for member in self.members if member["x"] == x and member["y"] == y]

    def tileUnder(self, member):
        return tileAt(self.area, member["x"], member["y"])

    # Whether wild enemies live on this kind of tile in this area
    def hasEncounters(self, tileType):
        return bool(self.area["encounters"].get(tileType))

    def addLog(self, text):
        self.log.append(text)
        del self.log[:-LOG_LENGTH]

    # ---------- turns ----------

    # Gives the current player's fighters their action points
    def startTurn(self):
        for member in self.members:
            member["ap"] = ACTION_POINTS if member["player"] == self.currentPlayer() else 0
        self.addLog(f"Day {self.day}: {self.currentPlayer()}'s turn.")

    # Passes the turn to the next player. After the last player a new day starts
    def endTurn(self):
        for member in self.team(self.currentPlayer()):
            member["ap"] = 0
        self.turnIndex += 1
        if self.turnIndex >= len(self.turnOrder):
            self.turnIndex = 0
            self.day += 1
        self.startTurn()

    # Why this fighter can't act right now, or None if they can
    def turnProblem(self, name):
        member = self.member(name)
        if member is None:
            return f"{name} isn't on this adventure"
        if member["player"] != self.currentPlayer():
            return f"It's {self.currentPlayer()}'s turn"
        if member["ap"] <= 0:
            return f"{name} is out of action points"
        return None

    # ---------- moving ----------

    # What it costs to step onto the tile, or None if you can't stand there
    def moveCost(self, x, y):
        if not inArea(self.area, x, y):
            return None
        return TILES[tileAt(self.area, x, y)]["moveCost"]

    # Why the fighter can't move to (x, y), or None if they can. Moves are one tile up, down, left or right
    def moveProblem(self, name, x, y):
        problem = self.turnProblem(name)
        if problem:
            return problem
        member = self.member(name)
        if abs(member["x"] - x) + abs(member["y"] - y) != 1:
            return "Fighters move one tile at a time"
        cost = self.moveCost(x, y)
        if cost is None:
            return "You can't go there"
        if cost > member["ap"]:
            return f"That costs {cost} action points and {name} has {member['ap']}"
        return None

    # The tiles the fighter can step onto right now, as {(x, y): cost}
    def moveChoices(self, name):
        member = self.member(name)
        if member is None:
            return {}
        choices = {}
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            x, y = member["x"] + dx, member["y"] + dy
            if self.moveProblem(name, x, y) is None:
                choices[(x, y)] = self.moveCost(x, y)
        return choices

    # Moves the fighter one tile and returns an event (see doAction). Stepping onto a tile with
    # wild enemies can start a battle (the event then has a "battle"). Raises ValueError if they can't
    def move(self, name, x, y, characters):
        problem = self.moveProblem(name, x, y)
        if problem:
            raise ValueError(problem)
        member = self.member(name)
        cost = self.moveCost(x, y)
        member["x"], member["y"] = x, y
        member["ap"] -= cost
        tile = TILES[self.tileUnder(member)]
        event = self.event("move", name, f"{name} {tile['arrive']}.", cost=cost)
        battle = self.encounter(member, characters[name], MOVE_ENCOUNTER_CHANCE)
        if battle:
            event["battle"] = battle
        return event

    # ---------- other actions ----------

    # What the fighter can do besides moving, for the action buttons. Each is
    # {kind, name, cost, problem} where problem is None if they can do it now
    def availableActions(self, name, characters):
        actions = []
        for kind, action in ACTIONS.items():
            actions.append({"kind": kind, "name": action["name"], "cost": action["cost"],
                            "problem": self.actionProblem(name, kind, characters)})
        return actions

    # Why the fighter can't do this action, or None if they can
    def actionProblem(self, name, kind, characters):
        problem = self.turnProblem(name)
        if problem:
            return problem
        action = ACTIONS[kind]
        member = self.member(name)
        if action["cost"] > member["ap"]:
            return f"{action['name']} costs {action['cost']} action points and {name} has {member['ap']}"
        if action["problem"]:
            return action["problem"](self, member, characters[name])
        return None

    # Does the action and returns an event {kind, name, text, cost, ...}. Raises ValueError if
    # the fighter can't do it. The event text is also added to the log
    def doAction(self, name, kind, characters):
        problem = self.actionProblem(name, kind, characters)
        if problem:
            raise ValueError(problem)
        action = ACTIONS[kind]
        member = self.member(name)
        member["ap"] -= action["cost"]
        return action["do"](self, member, characters[name])

    # Builds an event and logs its text
    def event(self, kind, name, text, **extra):
        self.addLog(text)
        return dict(kind=kind, name=name, text=text, **extra)

    # ---------- HP ----------

    # A fighter's HP, never more than their max (which can grow when they train health)
    def hp(self, name, characters):
        member = self.member(name)
        return min(member["hp"], maxHP(characters[name]))

    # For after a battle: sets the fighter's HP to what they had left (Battle.result()["hp"])
    def setHP(self, name, hp, characters):
        self.member(name)["hp"] = max(0, min(maxHP(characters[name]), round(hp)))

    # Mana works the same way: it's kept between battles, up to what the fighter can hold
    def mp(self, name, characters):
        return min(self.member(name)["mp"], maxMana(characters[name].mana))

    def setMP(self, name, mp, characters):
        self.member(name)["mp"] = max(0, min(maxMana(characters[name].mana), round(mp)))

    # ---------- wild enemies ----------

    # The wild enemies from data/enemies.json. If that file is broken there are none
    # (the Adventure setup screen shows why)
    def wildEnemies(self):
        if self.enemies is None:
            try:
                self.enemies = loadEnemies()
            except ValueError:
                self.enemies = {}
        return self.enemies

    # Maybe meets a wild enemy where the member stands. Returns {enemy, rare, text} for the screen
    # to start a battle with (enemy is a Character at a level that fits the fighter), or None
    def encounter(self, member, character, chance):
        table = self.area["encounters"].get(self.tileUnder(member))
        if not table or random.random() >= chance:
            return None
        enemy = pickEnemy(table, self.wildEnemies())
        if enemy is None:
            return None
        foe = makeEnemy(enemy, enemyLevel(enemy, character.level))
        rare = "A rare" if enemy["rare"] else "A wild"
        text = f"{rare} {foe.name} (Lv {foe.level}) jumps out at {character.name}!"
        self.addLog(text)
        return {"enemy": foe, "rare": enemy["rare"], "text": text}

    # After a battle with a wild enemy: the fighter keeps the HP and mana they had left, a win
    # gives XP (and maybe level ups), and a beaten fighter wakes up in the nearest town with
    # a little HP and no action points left. result is Battle.result() with the fighter on side 0.
    # Returns an event {kind: "battle", name, text, outcome, xp, levelsGained}; outcome is "won",
    # "lost" or "draw" (a fight that hit the turn limit level on HP)
    def finishBattle(self, name, result, enemy, characters):
        character = characters[name]
        member = self.member(name)
        self.setHP(name, result["hp"][0], characters)
        self.setMP(name, result["mp"][0], characters)
        xp = 0
        levelsGained = 0
        if result["winner"] == 0:
            outcome = "won"
            xp = fightXP(character.powerLevel(), enemy.powerLevel(), "win")
            levelsGained = character.gainXP(xp)
            text = f"{name} beat the {enemy.name} (Lv {enemy.level})! +{xp} XP."
            if levelsGained:
                text += f" Level up! {name} reached level {character.level}."
        elif result["winner"] == 1:
            outcome = "lost"
            member["x"], member["y"] = self.nearestTown(member)
            member["hp"] = max(1, round(maxHP(character) * KNOCKOUT_HP))
            member["ap"] = 0
            if result["knockout"]:
                text = f"{name} was knocked out by the {enemy.name} and carried back to town."
            else:
                text = f"{name} lost to the {enemy.name} on points and limped back to town."
        else:
            outcome = "draw"
            text = f"{name} and the {enemy.name} fought to a draw."
        return self.event("battle", name, text, outcome=outcome, xp=xp, levelsGained=levelsGained)

    # ---------- duels between players ----------

    # Other players' fighters close enough for this fighter to challenge (their names)
    def challengeTargets(self, name):
        member = self.member(name)
        if member is None:
            return []
        return [other["name"] for other in self.members
                if other["player"] != member["player"] and distance(member, other) <= CHALLENGE_RANGE]

    # Why this fighter can't challenge the target right now, or None if they can
    def challengeProblem(self, name, target):
        problem = self.turnProblem(name)
        if problem:
            return problem
        member, other = self.member(name), self.member(target)
        if other is None:
            return f"{target} isn't on this adventure"
        if other["player"] == member["player"]:
            return f"{target} is on your own team"
        if distance(member, other) > CHALLENGE_RANGE:
            return f"{target} is too far away. Walk onto their tile or next to it first"
        if CHALLENGE_COST > member["ap"]:
            return f"A challenge costs {CHALLENGE_COST} action points and {name} has {member['ap']}"
        return None

    # Challenges another player's fighter to a duel and pays the action points. Their player then
    # has to answer with answerChallenge. Returns an event {kind: "challenge", name, target, text,
    # cost}. Raises ValueError if the fighter can't
    def challenge(self, name, target):
        problem = self.challengeProblem(name, target)
        if problem:
            raise ValueError(problem)
        self.member(name)["ap"] -= CHALLENGE_COST
        self.challenged = {"challenger": name, "target": target}
        return self.event("challenge", name, f"{name} challenges {target} to a duel!", target=target,
                          cost=CHALLENGE_COST)

    # The challenged fighter's player says yes or no. Yes returns {kind: "accept", name, text,
    # duel: {challenger, target}} for the screen to start the duel with. No returns
    # {kind: "refuse", name, text, challenger, xpLost, pushed}: the fighter loses REFUSE_XP (only XP
    # towards their next level, never a level) and is pushed a tile away if there's room (pushed
    # is True then). Raises ValueError if nobody was challenged
    def answerChallenge(self, accept, characters):
        if self.challenged is None:
            raise ValueError("Nobody has been challenged")
        challenger, target = self.challenged["challenger"], self.challenged["target"]
        if accept:
            # the challenge stays open until the duel is over (finishDuel)
            return self.event("accept", target, f"{target} accepts! The duel is on.",
                              duel={"challenger": challenger, "target": target})
        self.challenged = None
        character = characters[target]
        xpLost = min(REFUSE_XP, character.xp)
        character.xp -= xpLost
        member = self.member(target)
        spot = self.pushBackSpot(self.member(challenger), member)
        text = f"{target} refuses the duel"
        text += f" and loses {xpLost} XP" if xpLost else ""
        if spot:
            member["x"], member["y"] = spot
            text += ", backing away a tile"
        return self.event("refuse", target, text + ".", challenger=challenger, xpLost=xpLost,
                          pushed=spot is not None)

    # The tile next to the member that's farthest from the challenger and can be stood on, or
    # None if no tile gets them any farther away. Straight back is tried first
    def pushBackSpot(self, challenger, member):
        here = distance(challenger, member)
        awayX = (member["x"] > challenger["x"]) - (member["x"] < challenger["x"])
        awayY = (member["y"] > challenger["y"]) - (member["y"] < challenger["y"])
        directions = [(awayX, awayY)] if abs(awayX) + abs(awayY) == 1 else []
        directions += [step for step in ((1, 0), (-1, 0), (0, 1), (0, -1)) if step not in directions]
        best, bestDistance = None, here
        for dx, dy in directions:
            x, y = member["x"] + dx, member["y"] + dy
            if self.moveCost(x, y) is None:
                continue
            away = abs(x - challenger["x"]) + abs(y - challenger["y"])
            if away > bestDistance:
                best, bestDistance = (x, y), away
        return best

    # After a duel: both fighters keep the HP and mana they had left. The winner gets fight XP
    # (more for beating someone stronger) and the loser is carried back to the nearest town like a
    # fighter beaten by a wild enemy. result is Battle.result() with the challenger on side 0.
    # Returns an event {kind: "duel", name, text, winner, loser, xp, levelsGained, history}; winner
    # and loser are names (None for a draw) and history is the line for the fight history
    def finishDuel(self, result, characters):
        if self.challenged is None:
            raise ValueError("There's no duel going on")
        names = [self.challenged["challenger"], self.challenged["target"]]
        self.challenged = None
        for i, name in enumerate(names):
            self.setHP(name, result["hp"][i], characters)
            self.setMP(name, result["mp"][i], characters)

        if result["winner"] is None:
            text = f"The duel between {names[0]} and {names[1]} ended in a draw."
            history = f"The fight between {names[0]} and {names[1]} ended in a draw (Adventure duel)"
            return self.event("duel", names[0], text, winner=None, loser=None, xp=0, levelsGained=0, history=history)

        winner, loser = names[result["winner"]], names[1 - result["winner"]]
        xp = fightXP(characters[winner].powerLevel(), characters[loser].powerLevel(), "win")
        levelsGained = characters[winner].gainXP(xp)
        loserMember = self.member(loser)
        loserMember["x"], loserMember["y"] = self.nearestTown(loserMember)
        loserMember["hp"] = max(1, round(maxHP(characters[loser]) * KNOCKOUT_HP))
        loserMember["ap"] = 0
        text = f"{winner} beat {loser} in a duel! +{xp} XP."
        if levelsGained:
            text += f" Level up! {winner} reached level {characters[winner].level}."
        text += f" {loser} was carried back to town."
        how = "by knockout" if result["knockout"] else "on points"
        history = f"{winner} has won the fight against {loser} {how} (Adventure duel)"
        return self.event("duel", names[0], text, winner=winner, loser=loser, xp=xp, levelsGained=levelsGained,
                          history=history)

    # The town tile closest to the member (the start tile if the area has no town)
    def nearestTown(self, member):
        towns = [(x, y) for y in range(self.area["height"]) for x in range(self.area["width"])
                 if tileAt(self.area, x, y) == "town"]
        if not towns:
            return self.area["start"]
        return min(towns, key=lambda spot: abs(spot[0] - member["x"]) + abs(spot[1] - member["y"]))

    # ---------- keeping up with the roster ----------

    # Fixes the adventure after fighters were deleted or given away, or players were renamed
    # or removed on the Characters screen. Returns False if nobody is left on the adventure
    def sync(self, characters, players):
        current = self.currentPlayer() if self.turnOrder else None
        renamed = {}
        kept = []
        for member in self.members:
            character = characters.get(member["name"])
            if character is None or character.owner == UNASSIGNED or character.owner not in players:
                continue
            if character.owner != member["player"]:
                # their old player is gone, so the player was renamed (not just given a fighter)
                if member["player"] not in players:
                    renamed[member["player"]] = character.owner
                member["player"] = character.owner
            kept.append(member)
        self.members = kept
        if self.challenged and not all(self.member(name) for name in self.challenged.values()):
            self.challenged = None

        # keep the turn order, following renames and dropping players with nobody left
        order = []
        for player in self.turnOrder + [member["player"] for member in kept]:
            player = renamed.get(player, player)
            if player not in order and self.team(player):
                order.append(player)
        self.turnOrder = order
        if not order:
            return False
        current = renamed.get(current, current)
        if current in order:
            self.turnIndex = order.index(current)
        else:
            # the player whose turn it was is gone, so the next one goes
            self.turnIndex = min(self.turnIndex, len(order) - 1)
            self.startTurn()
        return True

    # ---------- saving and loading ----------

    def toDict(self):
        return {
            "area": self.area["id"],
            "members": [dict(member) for member in self.members],
            "turnOrder": list(self.turnOrder),
            "turnIndex": self.turnIndex,
            "day": self.day,
            "log": list(self.log),
        }

    # Raises ValueError if the area file is missing or broken
    @staticmethod
    def fromDict(data, areasDir=AREAS_DIR):
        adventure = Adventure(loadArea(data["area"], areasDir))
        for memberData in data.get("members", []):
            member = {"name": memberData["name"], "player": memberData["player"],
                      "x": memberData.get("x", adventure.area["start"][0]),
                      "y": memberData.get("y", adventure.area["start"][1]),
                      "hp": memberData.get("hp", 1), "mp": memberData.get("mp", 0),
                      "ap": memberData.get("ap", 0)}
            # a fighter standing somewhere the map no longer allows goes back to the start
            if adventure.moveCost(member["x"], member["y"]) is None:
                member["x"], member["y"] = adventure.area["start"]
            adventure.members.append(member)
        adventure.turnOrder = list(data.get("turnOrder", []))
        adventure.turnIndex = data.get("turnIndex", 0)
        if not 0 <= adventure.turnIndex < max(1, len(adventure.turnOrder)):
            adventure.turnIndex = 0
        adventure.day = data.get("day", 1)
        adventure.log = list(data.get("log", []))
        return adventure


# A fighter's full HP, the same as in a battle
def maxHP(character):
    return character.health * HP_PER_HEALTH

# How many tiles apart two members are, walking up, down, left and right
def distance(member, other):
    return abs(member["x"] - other["x"]) + abs(member["y"] - other["y"])


# ---------- what each action does ----------

# Each action is a function (adventure, member, character) that does it and returns an event.
# The action points are already paid when it runs

def restProblem(adventure, member, character):
    if member["hp"] >= maxHP(character):
        return f"{character.name} is already at full HP"
    return None

def doRest(adventure, member, character):
    fullHP = maxHP(character)
    before = min(member["hp"], fullHP)
    if adventure.tileUnder(member) == "town":
        member["hp"] = fullHP
        text = f"{character.name} rested at the inn and is fully healed."
    else:
        member["hp"] = min(fullHP, before + max(1, round(fullHP * REST_HEAL)))
        text = f"{character.name} rested and healed {member['hp'] - before} HP."
    return adventure.event("rest", character.name, text, cost=REST_COST, heal=member["hp"] - before)

def doTrain(adventure, member, character):
    onDojo = adventure.tileUnder(member) == "dojo"
    sessions = DOJO_TRAINING_SESSIONS if onDojo else FIELD_TRAINING_SESSIONS
    levelBefore = character.level
    text = character.trainMany("random", sessions)
    if onDojo:
        levelAfterTraining = character.level
        character.gainXP(DOJO_BONUS_XP)
        text = f"At the dojo: {text} Dojo bonus +{DOJO_BONUS_XP} XP."
        if character.level > levelAfterTraining:
            text += f" Level up! {character.name} reached level {character.level}."
    return adventure.event("train", character.name, text, cost=TRAIN_COST,
                           levelsGained=character.level - levelBefore)

def exploreProblem(adventure, member, character):
    tile = TILES[adventure.tileUnder(member)]
    if not adventure.hasEncounters(adventure.tileUnder(member)):
        return f"There's nothing to find on {tile['name'].lower()} tiles here"
    return None

# Searching the tile is much more likely to turn up a wild enemy than walking past
def doExplore(adventure, member, character):
    battle = adventure.encounter(member, character, EXPLORE_ENCOUNTER_CHANCE)
    if battle:
        return dict(kind="explore", name=character.name, text=battle["text"], cost=EXPLORE_COST, battle=battle)
    return adventure.event("explore", character.name, f"{character.name} searched around but found nothing.",
                           cost=EXPLORE_COST)

# kind -> {name, cost, problem, do}. problem(adventure, member, character) returns why the action
# can't be done (or None), on top of the turn and action point checks. To add an action, write its
# functions and add it here: the buttons on the Adventure screen come from this
ACTIONS = {
    "rest": {"name": "Rest", "cost": REST_COST, "problem": restProblem, "do": doRest},
    "train": {"name": "Train", "cost": TRAIN_COST, "problem": None, "do": doTrain},
    "explore": {"name": "Explore", "cost": EXPLORE_COST, "problem": exploreProblem, "do": doExplore},
}
