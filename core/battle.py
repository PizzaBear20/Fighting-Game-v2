import random

from core.moves import STAT_LABELS, moveCost

# A battle between two fighters, played one turn at a time. Each turn one side acts, and what
# they do is chosen from outside: by the player, or by the AI with chooseAction(). Every turn
# gives back an event that ui/fight.py knows how to play. core/fight.py uses this with the AI
# on both sides to work out a whole fight up front.

# Battle settings
HP_PER_HEALTH = 10      # each health point is worth 10 HP so fights last long enough to watch
MAX_ROUNDS = 300        # if nobody is knocked out by then, whoever has more HP wins
CRIT_MULTIPLIER = 1.75  # critical hits do this much more damage
DEFENSE_SOFTENER = 15   # a fighter with this much defense takes half damage
MOVE_CHANCE = 0.7       # chance the AI uses a special move when one is ready
MULTI_HIT_STRENGTH = 0.7  # each multiHit hit uses this much of your strength
HEAL_BELOW = 0.6        # heal blocks are only worth using below this much HP
HIT_MANA = 2            # mana a fighter gets back when they're hit
DEFEND_DAMAGE = 0.5     # a defending fighter takes this much of the damage until their next turn
RUN_CHANCE_MIN = 0.3    # chance to run away from a much faster fighter
RUN_CHANCE_SPEED = 0.6  # how much more likely running is the faster you are (equal speed = 0.3 + 0.3)

# buffStat/debuffStat stat names -> the fighter's key in this battle
STAT_KEYS = {"strength": "attack", "defense": "defense", "speed": "speed", "battleIQ": "battleIQ"}
STAT_SHORT = {"strength": "STR", "defense": "DEF", "speed": "SPD", "battleIQ": "IQ"}

# ---------- mana ----------

# How much mana a fighter can hold, and how much they get back each time they act
def maxMana(mana):
    return 30 + mana * 4

def manaGain(mana):
    return 4 + mana // 3

# ---------- battle IQ ----------

# A number from 0 to 1 for how much smarter one fighter is than the other
def iqEdge(mine, theirs):
    return mine / (mine + theirs + 10)

def dodgeChance(defenderIQ, attackerIQ):
    return 0.03 + 0.3 * iqEdge(defenderIQ, attackerIQ)

def critChance(attackerIQ, defenderIQ):
    return 0.05 + 0.3 * iqEdge(attackerIQ, defenderIQ)

# ---------- running away ----------

def runChance(mySpeed, theirSpeed):
    return RUN_CHANCE_MIN + RUN_CHANCE_SPEED * mySpeed / (mySpeed + theirSpeed)

# ---------- status effects ----------

# A short label for a status, like "BURN 3" or "+4 STR 2". The number at the end is turns left
def statusLabel(status):
    effect = status['effect']
    if effect == 'burn':
        return f"BURN {status['turns']}"
    if effect == 'freeze':
        return f"FROZEN {status['turns']}"
    sign = "+" if effect == 'buffStat' else "-"
    return f"{sign}{status['amount']} {STAT_SHORT[status['stat']]} {status['turns']}"

# A line for the fight log saying what a newly added status does
def describeStatus(status, targetName):
    effect = status['effect']
    turns = status['turns']
    turnsText = f"{turns} turn" if turns == 1 else f"{turns} turns"
    if effect == 'burn':
        return f"{targetName} is burning ({status['power']} a turn for {turnsText})"
    if effect == 'freeze':
        return f"{targetName} is frozen for {turnsText}"
    change = "up" if effect == 'buffStat' else "down"
    return f"{targetName}'s {STAT_LABELS[status['stat']]} is {change} {status['amount']} for {turnsText}"

# ---------- the fighters ----------

# A plain copy of a character for one battle, so the battle never changes the Character.
# startHP/startMP are what they begin with (full HP and no mana unless told otherwise)
def battleFighter(character, startHP=None, startMP=None):
    fighter = {
        'name': character.name,
        'maxHP': character.health * HP_PER_HEALTH,
        'attack': character.strength,
        'defense': character.defense,
        'speed': character.speed,
        'battleIQ': character.battleIQ,
        'mana': character.mana,
        'maxMP': maxMana(character.mana),
        'moves': list(character.specialMoves),
        'look': dict(character.look),
    }
    # a fighter always starts with at least 1 HP, and never more than they can hold
    if startHP is None:
        startHP = fighter['maxHP']
    fighter['startHP'] = max(1, min(fighter['maxHP'], round(startHP)))
    fighter['startMP'] = max(0, min(fighter['maxMP'], round(startMP or 0)))
    return fighter


# ---------- the battle ----------

class Battle:
    # startHP and startMP are [side 0, side 1]. Leave a side as None for full HP / no mana.
    # maxTurns=None means the battle only ends by knockout or running away
    def __init__(self, character1, character2, startHP=None, startMP=None, maxTurns=MAX_ROUNDS, canRun=True):
        startHP = startHP or [None, None]
        startMP = startMP or [None, None]
        self.fighters = [battleFighter(character, startHP[i], startMP[i])
                         for i, character in enumerate((character1, character2))]
        self.hp = [fighter['startHP'] for fighter in self.fighters]
        self.mp = [fighter['startMP'] for fighter in self.fighters]
        self.shield = [0, 0]
        # burns, freezes, buffs and debuffs on each fighter. They count down on that fighter's turns
        self.statuses = [[], []]
        # a defending fighter takes less damage until their own next turn
        self.defending = [False, False]
        self.events = []
        self.maxTurns = maxTurns
        self.canRun = canRun
        self.fled = None        # the side that ran away, if one did
        self.turnSide = None    # whose turn it is, picked when someone first asks

    # ---------- the state of the battle ----------

    def isOver(self):
        if self.fled is not None or self.hp[0] == 0 or self.hp[1] == 0:
            return True
        return self.maxTurns is not None and len(self.events) >= self.maxTurns

    # 0 or 1 for whoever has more HP, or None for a draw (or if someone ran away)
    def winner(self):
        if self.fled is not None:
            return None
        if self.hp[0] > self.hp[1]:
            return 0
        if self.hp[1] > self.hp[0]:
            return 1
        return None

    def isKnockout(self):
        return self.hp[0] == 0 or self.hp[1] == 0

    # Everything about how the battle went. Same shape simulateFight has always returned, plus
    # each fighter's HP and mana at the end and who ran away
    def result(self):
        return {
            'fighters': self.fighters,
            'events': self.events,
            'winner': self.winner(),
            'knockout': self.isKnockout(),
            'fled': self.fled,
            'hp': list(self.hp),
            'mp': list(self.mp),
        }

    # Whose turn it is: 0, 1, or None once the battle is over.
    # The faster you are, the more often you get the turn
    def whoseTurn(self):
        if self.isOver():
            return None
        if self.turnSide is None:
            speed0 = self.stat(0, 'speed')
            if random.randrange(1, speed0 + self.stat(1, 'speed') + 1) <= speed0:
                self.turnSide = 0
            else:
                self.turnSide = 1
        return self.turnSide

    # A stat with buffs and debuffs counted. key is 'attack', 'defense', 'speed' or 'battleIQ'
    def stat(self, i, key):
        value = self.fighters[i][key]
        for status in self.statuses[i]:
            if status['effect'] in ('buffStat', 'debuffStat') and STAT_KEYS[status['stat']] == key:
                if status['effect'] == 'buffStat':
                    value += status['amount']
                else:
                    value -= status['amount']
        return max(1, value)

    def isFrozen(self, i):
        return any(status['effect'] == 'freeze' for status in self.statuses[i])

    # What the start of this fighter's next turn will leave them with, before they act:
    # (HP after burns, mana after it refills, whether they lose the turn)
    def turnPreview(self, i):
        hp = self.hp[i]
        for status in self.statuses[i]:
            if status['effect'] == 'burn' and hp > 0:
                hp -= min(hp, status['power'])
        losesTurn = hp == 0 or self.isFrozen(i)
        mp = self.mp[i]
        if not losesTurn:
            mp = min(self.fighters[i]['maxMP'], mp + manaGain(self.fighters[i]['mana']))
        return hp, mp, losesTurn

    # ---------- choosing what to do ----------

    # Everything this fighter could do on their turn. Each action is a dict with 'kind'
    # ('attack', 'move', 'defend' or 'run'), 'name', 'cost' and 'affordable'. Moves also have
    # 'move' and 'index'. Mana is counted as it will be once their turn starts. Empty if
    # they're frozen or burned out and lose the turn
    def availableActions(self, i):
        hp, mp, losesTurn = self.turnPreview(i)
        if losesTurn:
            return []
        actions = [{'kind': 'attack', 'name': "Attack", 'cost': 0, 'affordable': True}]
        for index, move in enumerate(self.fighters[i]['moves']):
            cost = moveCost(move)
            actions.append({'kind': 'move', 'name': move['name'], 'move': move, 'index': index,
                            'cost': cost, 'affordable': cost <= mp})
        actions.append({'kind': 'defend', 'name': "Defend", 'cost': 0, 'affordable': True})
        if self.canRun:
            actions.append({'kind': 'run', 'name': "Run", 'cost': 0, 'affordable': True})
        return actions

    # Whether a block would do anything useful right now. hp is the fighter's HP this turn
    def blockIsUseful(self, i, block, hp):
        effect = block['effect']
        if effect not in BLOCK_ACTIONS:
            return False
        if effect == 'heal':
            return hp <= self.fighters[i]['maxHP'] * HEAL_BELOW
        if effect == 'shield':
            return self.shield[i] == 0
        if effect == 'freeze':
            return not self.isFrozen(1 - i)
        return True

    # The AI's pick: a special move it can afford and that makes sense right now (most of the
    # time), otherwise a basic attack. None if the fighter loses the turn anyway
    def chooseAction(self, i):
        hp, mp, losesTurn = self.turnPreview(i)
        if losesTurn:
            return None
        usable = []
        attack = None
        for action in self.availableActions(i):
            if action['kind'] == 'attack':
                attack = action
            elif action['kind'] == 'move' and action['affordable']:
                if any(self.blockIsUseful(i, block, hp) for block in action['move']['blocks']):
                    usable.append(action)
        if usable and random.random() < MOVE_CHANCE:
            return random.choice(usable)
        return attack

    # ---------- taking a turn ----------

    # Plays one turn for side i, who must be whoseTurn(). action is one of availableActions(i)
    # (ignored, so None is fine, when the fighter loses the turn). Returns the turn's event
    def takeTurn(self, i, action):
        if self.isOver():
            raise ValueError("The battle is already over")
        if i != self.whoseTurn():
            raise ValueError(f"It's not {self.fighters[i]['name']}'s turn")
        losesTurn = self.turnPreview(i)[2]
        if not losesTurn:
            action = self.checkAction(i, action)

        event = {'attacker': i, 'kind': 'hit', 'move': None, 'hits': [], 'heal': 0, 'shieldGain': 0,
                 'burn': 0, 'applied': [], 'ended': []}
        frozen = self.startTurn(i, event)
        if self.hp[i] == 0:
            event['kind'] = 'burnedOut'
        elif frozen:
            event['kind'] = 'frozen'
        else:
            me = self.fighters[i]
            self.mp[i] = min(me['maxMP'], self.mp[i] + manaGain(me['mana']))
            self.doAction(i, action, event)

        self.endTurn(event)
        # getting hit builds a little mana too
        if any(not hit['dodged'] for hit in event['hits']):
            them = self.fighters[1 - i]
            self.mp[1 - i] = min(them['maxMP'], self.mp[1 - i] + HIT_MANA)
        event['damage'] = sum(hit['damage'] for hit in event['hits'])
        event['blocked'] = sum(hit['blocked'] for hit in event['hits'])
        event['hp'] = list(self.hp)
        event['mp'] = list(self.mp)
        event['shield'] = list(self.shield)
        event['statuses'] = [[dict(status) for status in self.statuses[side]] for side in (0, 1)]
        event['defending'] = list(self.defending)
        self.events.append(event)
        self.turnSide = None
        return event

    # ---------- rounds (both sides pick at once) ----------

    # Who goes first in a round where both sides picked at the same time: the faster fighter
    # (buffs and debuffs counted), or a coin flip if they're just as fast. Returns [first, second]
    def roundOrder(self):
        speed0, speed1 = self.stat(0, 'speed'), self.stat(1, 'speed')
        if speed0 > speed1 or (speed0 == speed1 and random.random() < 0.5):
            return [0, 1]
        return [1, 0]

    # Raises ValueError with a message to show if either side's pick for the round isn't allowed
    def checkRound(self, actions):
        for i in (0, 1):
            if self.availableActions(i):
                self.checkAction(i, actions[i])

    # Plays a round where each side picked their action before seeing the other's (a duel).
    # actions is [side 0's action, side 1's action]; a side that loses the turn can pass None.
    # The faster fighter acts first, then the other, unless the battle ended in between.
    # Raises ValueError (before anything happens) if a pick isn't allowed. Returns the events
    def takeRound(self, actions):
        if self.isOver():
            raise ValueError("The battle is already over")
        self.checkRound(actions)
        events = []
        for i in self.roundOrder():
            if self.isOver():
                break
            action = actions[i]
            # what the first fighter did can change what the second can do. Getting frozen or
            # burned out just loses the turn; anything else that's no longer possible becomes an attack
            if self.availableActions(i):
                try:
                    action = self.checkAction(i, action)
                except ValueError:
                    action = self.availableActions(i)[0]
            self.turnSide = i
            events.append(self.takeTurn(i, action))
        return events

    # Makes sure the action is one this fighter can do right now. Returns the matching
    # action from availableActions, or raises ValueError with a message to show the player
    def checkAction(self, i, action):
        if not action or 'kind' not in action:
            raise ValueError("Pick something to do this turn")
        for available in self.availableActions(i):
            if available['kind'] != action['kind']:
                continue
            if available['kind'] == 'move' and available['index'] != action.get('index'):
                continue
            if not available['affordable']:
                raise ValueError(f"Not enough mana for {available['name']}")
            return available
        raise ValueError(f"{self.fighters[i]['name']} can't do that right now")

    def doAction(self, i, action, event):
        kind = action['kind']
        if kind == 'move':
            move = action['move']
            self.mp[i] -= moveCost(move)
            event['kind'] = 'move'
            event['move'] = move
            # blocks happen in order. Battles skip blocks they don't know
            for block in move['blocks']:
                blockAction = BLOCK_ACTIONS.get(block['effect'])
                if blockAction is not None:
                    blockAction(self, i, block, event)
        elif kind == 'defend':
            self.defending[i] = True
            event['kind'] = 'defend'
        elif kind == 'run':
            if random.random() < runChance(self.stat(i, 'speed'), self.stat(1 - i, 'speed')):
                self.fled = i
                event['kind'] = 'run'
            else:
                event['kind'] = 'runFailed'
        else:
            self.strike(i, event, self.stat(i, 'attack'), canDodge=True)
            if event['hits'][0]['dodged']:
                event['kind'] = 'dodge'
            elif event['hits'][0]['crit']:
                event['kind'] = 'crit'

    # Burns hurt and statuses count down at the start of the fighter's own turn, and their
    # defend from last turn ends. Returns True if the fighter is frozen and loses this turn
    def startTurn(self, i, event):
        self.defending[i] = False
        frozen = False
        for status in self.statuses[i]:
            if status['effect'] == 'burn' and self.hp[i] > 0:
                burnDamage = min(self.hp[i], status['power'])
                self.hp[i] -= burnDamage
                event['burn'] += burnDamage
            elif status['effect'] == 'freeze':
                frozen = True
            status['turns'] -= 1
        return frozen

    # Statuses that have run out are taken off at the end of the turn
    def endTurn(self, event):
        for i in (0, 1):
            for status in self.statuses[i]:
                if status['turns'] <= 0:
                    event['ended'].append({'target': i, 'status': status})
            self.statuses[i] = [status for status in self.statuses[i] if status['turns'] > 0]

    # Lands one hit from fighter i on the other fighter. Defense makes it smaller, defending
    # halves it and a shield soaks it up first. Hits that canDodge can also be dodged or be crits
    def strike(self, i, event, rawDamage, canDodge):
        defender = 1 - i
        hit = {'damage': 0, 'blocked': 0, 'crit': False, 'dodged': False}
        event['hits'].append(hit)
        if canDodge and random.random() < dodgeChance(self.stat(defender, 'battleIQ'), self.stat(i, 'battleIQ')):
            hit['dodged'] = True
            return
        if canDodge and random.random() < critChance(self.stat(i, 'battleIQ'), self.stat(defender, 'battleIQ')):
            hit['crit'] = True
            rawDamage *= CRIT_MULTIPLIER
        softened = DEFENSE_SOFTENER / (DEFENSE_SOFTENER + self.stat(defender, 'defense'))
        damage = rawDamage * random.uniform(0.8, 1.2) * softened
        if self.defending[defender]:
            damage *= DEFEND_DAMAGE
        damage = max(1, round(damage))
        blocked = min(self.shield[defender], damage)
        self.shield[defender] -= blocked
        self.hp[defender] = max(0, self.hp[defender] - (damage - blocked))
        hit['damage'] = damage - blocked
        hit['blocked'] = blocked

    # Puts a status from a block on the target
    def addStatus(self, target, block, event):
        status = dict(block)
        if block['effect'] == 'freeze':
            # freezing someone who is already frozen makes it last longer
            for oldStatus in self.statuses[target]:
                if oldStatus['effect'] == 'freeze':
                    oldStatus['turns'] += block['turns']
                    event['applied'].append({'target': target, 'status': status})
                    return
        self.statuses[target].append(status)
        event['applied'].append({'target': target, 'status': dict(status)})


# ---------- what each block does in a battle ----------
# Each one gets the battle, the fighter using the move, the block and the event to fill in

def doDamage(battle, i, block, event):
    if battle.hp[1 - i] > 0:
        battle.strike(i, event, battle.stat(i, 'attack') + block['power'], canDodge=True)

def doMultiHit(battle, i, block, event):
    for count in range(block['hits']):
        if battle.hp[1 - i] > 0:
            battle.strike(i, event, battle.stat(i, 'attack') * MULTI_HIT_STRENGTH + block['power'], canDodge=False)

def doHeal(battle, i, block, event):
    amount = min(block['power'], battle.fighters[i]['maxHP'] - battle.hp[i])
    battle.hp[i] += amount
    event['heal'] += amount

def doShield(battle, i, block, event):
    battle.shield[i] += block['power']
    event['shieldGain'] += block['power']

def doStatusOnEnemy(battle, i, block, event):
    battle.addStatus(1 - i, block, event)

def doStatusOnSelf(battle, i, block, event):
    battle.addStatus(i, block, event)

BLOCK_ACTIONS = {
    'damage': doDamage,
    'multiHit': doMultiHit,
    'heal': doHeal,
    'shield': doShield,
    'burn': doStatusOnEnemy,
    'freeze': doStatusOnEnemy,
    'buffStat': doStatusOnSelf,
    'debuffStat': doStatusOnEnemy,
}
