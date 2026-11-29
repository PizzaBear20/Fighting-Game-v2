import random

# A special move is a name plus a list of effect blocks that happen in order:
#   {"name": "Fire Punch", "blocks": [{"effect": "damage", "power": 6}, {"effect": "burn", "power": 2, "turns": 3}]}
# This file only says what each block is, what it costs and how to describe it.
# How a block plays out is up to each fight system (core/battle.py is the turn-based one).
#
# To add a new block, add one entry to BLOCKS with addBlock(). Then teach the fight
# systems what it does. Fights skip blocks they don't know yet. The Move Creator
# (ui/movecreator.py) builds its controls from BLOCKS, so the new block shows up there too.

# Mana a move costs on top of its points
BASE_MANA_COST = 15

# Limits for moves made in the Move Creator
MAX_BLOCKS = 5
MAX_MOVE_NAME_LENGTH = 30

# Stats that buffStat and debuffStat can change
BUFF_STATS = ["strength", "defense", "speed", "battleIQ"]
STAT_LABELS = {"strength": "strength", "defense": "defense", "speed": "speed", "battleIQ": "battle IQ"}


# ---------- settings ----------

# A whole number setting, like power or turns
def numberSetting(low, high):
    return {"min": low, "max": high}

# A setting that is one of a few choices, like which stat to buff. labels can give a
# choice a nicer name to show on screen, like "battle IQ" for "battleIQ"
def choiceSetting(choices, labels=None):
    return {"choices": list(choices), "labels": dict(labels or {})}

# How a setting's value is shown on screen
def settingValueLabel(setting, value):
    return setting.get("labels", {}).get(value, str(value))


# ---------- the blocks ----------

# block id -> {id, name, color, settings, points, describe}
BLOCKS = {}

# points(block) is how much of a move's budget the block uses.
# describe(block) is a short line saying what it does
def addBlock(id, name, color, settings, points, describe):
    BLOCKS[id] = {
        "id": id,
        "name": name,
        "color": color,
        "settings": settings,
        "points": points,
        "describe": describe,
    }

def plural(count, word):
    return f"{count} {word}" if count == 1 else f"{count} {word}s"

addBlock("damage", "Damage", "#ff6b6b",
         {"power": numberSetting(1, 150)},
         lambda b: b["power"] / 3,
         lambda b: f"+{b['power']} damage")

# extra hits after the second one cost more because each hit also uses some of your strength
addBlock("multiHit", "Multi Hit", "#00d2d3",
         {"hits": numberSetting(2, 5), "power": numberSetting(1, 75)},
         lambda b: b["hits"] * b["power"] / 3 + (b["hits"] - 2) * 2,
         lambda b: f"{b['hits']} hits (+{b['power']} each), can't be dodged")

addBlock("heal", "Heal", "#4cd964",
         {"power": numberSetting(1, 400)},
         lambda b: b["power"] / 8,
         lambda b: f"heals {b['power']} HP")

addBlock("shield", "Shield", "#ff9f43",
         {"power": numberSetting(1, 300)},
         lambda b: b["power"] / 6,
         lambda b: f"shield blocks {b['power']} damage")

addBlock("burn", "Burn", "#ff7a2f",
         {"power": numberSetting(1, 30), "turns": numberSetting(1, 5)},
         lambda b: b["power"] * b["turns"] / 3,
         lambda b: f"burns for {b['power']} a turn for {plural(b['turns'], 'turn')}")

addBlock("freeze", "Freeze", "#7fd6ff",
         {"turns": numberSetting(1, 3)},
         lambda b: b["turns"] * 5,
         lambda b: f"freezes the enemy for {plural(b['turns'], 'turn')}")

addBlock("buffStat", "Buff", "#ffd34d",
         {"stat": choiceSetting(BUFF_STATS, STAT_LABELS), "amount": numberSetting(1, 30), "turns": numberSetting(1, 5)},
         lambda b: b["amount"] * b["turns"] / 3,
         lambda b: f"+{b['amount']} {STAT_LABELS[b['stat']]} for {plural(b['turns'], 'turn')}")

addBlock("debuffStat", "Debuff", "#b47cff",
         {"stat": choiceSetting(BUFF_STATS, STAT_LABELS), "amount": numberSetting(1, 30), "turns": numberSetting(1, 5)},
         lambda b: b["amount"] * b["turns"] / 3,
         lambda b: f"enemy -{b['amount']} {STAT_LABELS[b['stat']]} for {plural(b['turns'], 'turn')}")


# ---------- single blocks ----------

# Makes a block. Settings left out start at their lowest value (or first choice), and
# numbers are kept between min and max
def makeBlock(effect, **values):
    if effect not in BLOCKS:
        raise ValueError(f"unknown move block '{effect}'")
    block = {"effect": effect}
    for name, setting in BLOCKS[effect]["settings"].items():
        if "choices" in setting:
            value = values.get(name, setting["choices"][0])
            if value not in setting["choices"]:
                raise ValueError(f"'{value}' isn't a choice for {name}")
        else:
            value = int(values.get(name, setting["min"]))
            value = max(setting["min"], min(setting["max"], value))
        block[name] = value
    return block

def blockPoints(block):
    if block["effect"] not in BLOCKS:
        return 0
    return BLOCKS[block["effect"]]["points"](block)

def describeBlock(block):
    if block["effect"] not in BLOCKS:
        return f"unknown block '{block['effect']}'"
    return BLOCKS[block["effect"]]["describe"](block)

def blockColor(block, default="#ffdd57"):
    return BLOCKS.get(block["effect"], {}).get("color", default)


# ---------- whole moves ----------

def makeMove(name, blocks):
    return {"name": name, "blocks": blocks}

# How much "budget" the move uses. Always at least 1
def movePoints(move):
    return max(1, round(sum(blockPoints(block) for block in move["blocks"])))

# Stronger moves cost more mana
def moveCost(move):
    return BASE_MANA_COST + movePoints(move)

# A short line saying what a move does, like "+6 damage, then burns for 2 a turn for 3 turns"
def describeMove(move):
    return ", then ".join(describeBlock(block) for block in move["blocks"])

# The color of the move's first block. Handy for showing the move on screen
def moveColor(move, default="#ffdd57"):
    if not move["blocks"]:
        return default
    return blockColor(move["blocks"][0], default)


# ---------- old moves ----------

# Before blocks, a move was {name, type, bonus}. The power is picked so the new move hits
# exactly as hard as the old one did (and costs the same mana)
def convertOldMove(oldMove):
    bonus = oldMove["bonus"]
    if oldMove["type"] == "Strength":
        block = makeBlock("damage", power=bonus * 3)
    elif oldMove["type"] == "Speed":
        block = makeBlock("multiHit", hits=2, power=int(bonus * 1.5 + 0.5))
    elif oldMove["type"] == "Health":
        block = makeBlock("heal", power=bonus * 8)
    else:
        block = makeBlock("shield", power=bonus * 6)
    return makeMove(oldMove["name"], [block])


# ---------- making your own moves ----------

# Why a move can't be saved with this budget, or None if it's fine
def moveProblem(move, budget):
    name = move["name"].strip()
    if not name:
        return "Give the move a name"
    if len(name) > MAX_MOVE_NAME_LENGTH:
        return f"Move names can be at most {MAX_MOVE_NAME_LENGTH} letters long"
    if not move["blocks"]:
        return "Add at least one block"
    if len(move["blocks"]) > MAX_BLOCKS:
        return f"A move can have at most {MAX_BLOCKS} blocks"
    for block in move["blocks"]:
        if block["effect"] not in BLOCKS:
            return f"Unknown block '{block['effect']}'"
    if movePoints(move) > budget:
        return f"Over budget by {movePoints(move) - budget} pts"
    return None


# ---------- random names ----------

NAME_PREFIXES = [
    "Shadow", "Fire", "Thunder", "Ice", "Mystic", "Solar", "Lunar", "Aqua", "Terra", "Wind",
    "Dark", "Light", "Storm", "Iron", "Steel", "Golden", "Crystal", "Arcane", "Divine", "Phantom",
    "Inferno", "Frost", "Electro", "Gravity", "Spectral", "Void", "Nebula", "Galactic", "Titan", "Venom",
    "Blazing", "Frozen", "Electric", "Mystical", "Celestial", "Enchanted", "Fiery", "Silent", "Ethereal", "Obsidian",
    "Radiant", "Corrupted", "Sacred", "Vengeful", "Ancient", "Eternal", "Shattered", "Omnipotent", "Astral", "Dread"
]

NAME_ELEMENTS = [
    "Dragon", "Phoenix", "Tiger", "Wolf", "Eagle", "Serpent", "Griffin", "Leviathan", "Basilisk", "Unicorn",
    "Flame", "Crystal", "Shadow", "Star", "Moon", "Sun", "Stone", "Storm", "Thunder", "Blizzard",
    "Inferno", "Glacier", "Tempest", "Hurricane", "Tornado", "Meteor", "Nebula", "Quasar", "Vortex", "Galaxy",
    "Mystic", "Arcane", "Celestial", "Ether", "Chaos", "Aura", "Spirit", "Void", "Illusion", "Mirage",
    "Specter", "Frost", "Volt", "Inferno", "Nebula", "Cosmos", "Phantom", "Aether", "Rift", "Oblivion",
    "Berserker", "Oracle", "Warrior", "Mage", "Sentinel", "Guardian", "Champion", "Knight", "Assassin", "Vanguard"
]

NAME_SUFFIXES = [
    "Blast", "Strike", "Wave", "Fury", "Roar", "Blade", "Storm", "Flare", "Punch", "Rage",
    "Slash", "Burst", "Beam", "Surge", "Claw", "Crash", "Dash", "Howl", "Shock", "Quake",
    "Vortex", "Torrent", "Bolt", "Gale", "Blaze", "Nova", "Slam", "Sting", "Wrath", "Pulse",
    "Inferno", "Eruption", "Cascade", "Maelstrom", "Explosion", "Onslaught", "Cataclysm", "Tempest", "Tornado", "Hurricane",
    "Blitz", "Frenzy", "Crush", "Rampage", "Strike", "Charge", "Assault", "Volley", "Sweep", "Crush"
]

# A name like "Frost Tiger", "Iron Slam", "Dragon Fury" or "Solar Phoenix Blast"
def randomMoveName():
    nameFormat = random.randrange(1, 5)
    if nameFormat == 1:
        return random.choice(NAME_PREFIXES) + " " + random.choice(NAME_ELEMENTS)
    elif nameFormat == 2:
        return random.choice(NAME_PREFIXES) + " " + random.choice(NAME_SUFFIXES)
    elif nameFormat == 3:
        return random.choice(NAME_ELEMENTS) + " " + random.choice(NAME_SUFFIXES)
    else:
        return random.choice(NAME_PREFIXES) + " " + random.choice(NAME_ELEMENTS) + " " + random.choice(NAME_SUFFIXES)
