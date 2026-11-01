# Levels and XP. Every number for leveling is at the top of this file so it's easy to tune.
# A fighter keeps their level, the XP they have towards the next level and stat points they
# haven't spent yet. This file doesn't change fighters itself (except awardFightXP), it just
# does the math

# ---------- settings ----------

# XP needed to go from level L to L+1 is XP_BASE * L ** XP_CURVE. A curve above 1 makes the
# first levels quick and later ones slower. With 20 and 1.5: 20, 57, 104, 160, 224, ...
XP_BASE = 20
XP_CURVE = 1.5

# XP from a fight
WIN_XP = 30
DRAW_XP = 15
LOSS_XP = 10
# Beating (or drawing with) someone stronger gives extra XP. Someone twice as strong gives
# UPSET_BONUS times the XP on top, and the extra is never more than MAX_UPSET_BONUS times
UPSET_BONUS = 1.0
MAX_UPSET_BONUS = 2.0

# XP from each training session
TRAINING_XP = 2

# What each level up gives
STAT_POINTS_PER_LEVEL = 3

# The most points a single move can use (see movePoints in core/moves.py)
MOVE_BUDGET_START = 6
MOVE_BUDGET_PER_LEVEL = 3

# A fighter gets one more move slot at each of these levels
MOVE_SLOT_LEVELS = [1, 3, 6, 10, 15, 21, 28, 36]

# Fighters from before levels existed start at a level that fits how strong they are. Each
# point of power above FRESH_POWER (the strongest a new fighter can be) counts as this much XP
FRESH_POWER = 26
XP_PER_EXTRA_POWER = 10


# ---------- the level curve ----------

# XP needed to go from this level to the next one
def xpToNextLevel(level):
    return round(XP_BASE * level ** XP_CURVE)

# Returns (level, xp towards the next level) for a fighter that earned this much XP since level 1
def levelFromTotalXP(totalXP):
    level = 1
    while totalXP >= xpToNextLevel(level):
        totalXP -= xpToNextLevel(level)
        level += 1
    return level, totalXP


# ---------- what levels unlock ----------

def moveBudget(level):
    return MOVE_BUDGET_START + MOVE_BUDGET_PER_LEVEL * (level - 1)

def moveSlots(level):
    return sum(1 for slotLevel in MOVE_SLOT_LEVELS if slotLevel <= level)

# The next level that gives a move slot, or None if there aren't any more
def nextSlotLevel(level):
    for slotLevel in MOVE_SLOT_LEVELS:
        if slotLevel > level:
            return slotLevel
    return None


# ---------- earning XP ----------

# XP for one fighter after a fight. result is "win", "draw" or "loss"
def fightXP(myPower, theirPower, result):
    if result == "win":
        xp = WIN_XP
    elif result == "draw":
        xp = DRAW_XP
    else:
        xp = LOSS_XP
    if result != "loss" and theirPower > myPower:
        bonus = min(MAX_UPSET_BONUS, UPSET_BONUS * (theirPower / max(1, myPower) - 1))
        xp += round(xp * bonus)
    return xp

# Gives both fighters their XP after a fight. winner is 0, 1 or None for a draw (like
# simulateFight's result). Returns a list with {name, xp, levelsGained, level} for each fighter
def awardFightXP(character1, character2, winner):
    fighters = [character1, character2]
    powers = [character.powerLevel() for character in fighters]
    rewards = []
    for i in (0, 1):
        if winner is None:
            result = "draw"
        elif winner == i:
            result = "win"
        else:
            result = "loss"
        xp = fightXP(powers[i], powers[1 - i], result)
        levelsGained = fighters[i].gainXP(xp)
        rewards.append({"name": fighters[i].name, "xp": xp, "levelsGained": levelsGained, "level": fighters[i].level})
    return rewards

# A line like "Zed +45 XP, Bob +10 XP. Level up! Zed reached level 3" for the rewards above
def describeRewards(rewards):
    message = ", ".join(f"{reward['name']} +{reward['xp']} XP" for reward in rewards)
    leveled = [f"{reward['name']} reached level {reward['level']}" for reward in rewards if reward["levelsGained"]]
    if leveled:
        message += ". Level up! " + " and ".join(leveled)
    return message


# ---------- old saves ----------

# Returns (level, xp towards the next level) for a fighter from before levels existed
def startingLevel(power):
    return levelFromTotalXP(max(0, power - FRESH_POWER) * XP_PER_EXTRA_POWER)
