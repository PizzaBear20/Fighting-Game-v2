import random

from core.moves import STAT_LABELS, moveCost

# Fight settings
HP_PER_HEALTH = 10      # each health point is worth 10 HP so fights last long enough to watch
MAX_ROUNDS = 300        # if nobody is knocked out by then, whoever has more HP wins
CRIT_MULTIPLIER = 1.75  # critical hits do this much more damage
DEFENSE_SOFTENER = 15   # a fighter with this much defense takes half damage
MOVE_CHANCE = 0.7       # chance of using a special move when one is ready
MULTI_HIT_STRENGTH = 0.7  # each multiHit hit uses this much of your strength
HEAL_BELOW = 0.6        # heal blocks are only worth using below this much HP

# buffStat/debuffStat stat names -> the fighter's key in this fight
STAT_KEYS = {"strength": "attack", "defense": "defense", "speed": "speed", "battleIQ": "battleIQ"}
STAT_SHORT = {"strength": "STR", "defense": "DEF", "speed": "SPD", "battleIQ": "IQ"}

# ---------- mana ----------

# How much mana a fighter can hold, and how much they get back each time they attack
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

# Works out the whole fight ahead of time. The fight window then plays it back as an animation.
# Each round one fighter takes a turn. An event in the list says what happened that turn
def simulateFight(character1, character2):
    fighters = []
    for character in (character1, character2):
        fighters.append({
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
        })

    hp = [fighters[0]['maxHP'], fighters[1]['maxHP']]
    mp = [0, 0]
    shield = [0, 0]
    # burns, freezes, buffs and debuffs on each fighter. They count down on that fighter's turns
    statuses = [[], []]
    events = []

    # A stat with buffs and debuffs counted. key is 'attack', 'defense', 'speed' or 'battleIQ'
    def stat(i, key):
        value = fighters[i][key]
        for status in statuses[i]:
            if status['effect'] in ('buffStat', 'debuffStat') and STAT_KEYS[status['stat']] == key:
                if status['effect'] == 'buffStat':
                    value += status['amount']
                else:
                    value -= status['amount']
        return max(1, value)

    def isFrozen(i):
        return any(status['effect'] == 'freeze' for status in statuses[i])

    # Lands one hit on the defender. Defense makes it smaller and a shield soaks it up first.
    # Hits that canDodge can also be dodged or be critical hits
    def strike(event, rawDamage, canDodge):
        attacker = event['attacker']
        defender = 1 - attacker
        hit = {'damage': 0, 'blocked': 0, 'crit': False, 'dodged': False}
        event['hits'].append(hit)
        if canDodge and random.random() < dodgeChance(stat(defender, 'battleIQ'), stat(attacker, 'battleIQ')):
            hit['dodged'] = True
            return
        if canDodge and random.random() < critChance(stat(attacker, 'battleIQ'), stat(defender, 'battleIQ')):
            hit['crit'] = True
            rawDamage *= CRIT_MULTIPLIER
        softened = DEFENSE_SOFTENER / (DEFENSE_SOFTENER + stat(defender, 'defense'))
        damage = max(1, round(rawDamage * random.uniform(0.8, 1.2) * softened))
        blocked = min(shield[defender], damage)
        shield[defender] -= blocked
        hp[defender] = max(0, hp[defender] - (damage - blocked))
        hit['damage'] = damage - blocked
        hit['blocked'] = blocked

    # Puts a status from a block on the target
    def addStatus(target, block, event):
        status = dict(block)
        if block['effect'] == 'freeze':
            # freezing someone who is already frozen makes it last longer
            for oldStatus in statuses[target]:
                if oldStatus['effect'] == 'freeze':
                    oldStatus['turns'] += block['turns']
                    event['applied'].append({'target': target, 'status': status})
                    return
        statuses[target].append(status)
        event['applied'].append({'target': target, 'status': dict(status)})

    # ---------- what each block does in this fight ----------
    # Each one gets the fighter using the move, the block and the event to fill in

    def doDamage(i, block, event):
        if hp[1 - i] > 0:
            strike(event, stat(i, 'attack') + block['power'], canDodge=True)

    def doMultiHit(i, block, event):
        for count in range(block['hits']):
            if hp[1 - i] > 0:
                strike(event, stat(i, 'attack') * MULTI_HIT_STRENGTH + block['power'], canDodge=False)

    def doHeal(i, block, event):
        amount = min(block['power'], fighters[i]['maxHP'] - hp[i])
        hp[i] += amount
        event['heal'] += amount

    def doShield(i, block, event):
        shield[i] += block['power']
        event['shieldGain'] += block['power']

    def doStatusOnEnemy(i, block, event):
        addStatus(1 - i, block, event)

    def doStatusOnSelf(i, block, event):
        addStatus(i, block, event)

    blockActions = {
        'damage': doDamage,
        'multiHit': doMultiHit,
        'heal': doHeal,
        'shield': doShield,
        'burn': doStatusOnEnemy,
        'freeze': doStatusOnEnemy,
        'buffStat': doStatusOnSelf,
        'debuffStat': doStatusOnEnemy,
    }

    # Whether a block would do anything useful right now
    def blockIsUseful(i, block):
        effect = block['effect']
        if effect not in blockActions:
            return False
        if effect == 'heal':
            return hp[i] <= fighters[i]['maxHP'] * HEAL_BELOW
        if effect == 'shield':
            return shield[i] == 0
        if effect == 'freeze':
            return not isFrozen(1 - i)
        return True

    # Picks a special move the fighter can afford and that makes sense right now, or None
    def chooseMove(i):
        usable = []
        for move in fighters[i]['moves']:
            if moveCost(move) > mp[i]:
                continue
            if not any(blockIsUseful(i, block) for block in move['blocks']):
                continue
            usable.append(move)
        if usable and random.random() < MOVE_CHANCE:
            return random.choice(usable)
        return None

    # Burns hurt and statuses count down at the start of the fighter's own turn.
    # Returns True if the fighter is frozen and loses this turn
    def startTurn(i, event):
        frozen = False
        for status in statuses[i]:
            if status['effect'] == 'burn' and hp[i] > 0:
                burnDamage = min(hp[i], status['power'])
                hp[i] -= burnDamage
                event['burn'] += burnDamage
            elif status['effect'] == 'freeze':
                frozen = True
            status['turns'] -= 1
        return frozen

    # Statuses that have run out are taken off at the end of the turn
    def endTurn(event):
        for i in (0, 1):
            for status in statuses[i]:
                if status['turns'] <= 0:
                    event['ended'].append({'target': i, 'status': status})
            statuses[i] = [status for status in statuses[i] if status['turns'] > 0]

    # The faster you are, the more often you get the turn
    while hp[0] > 0 and hp[1] > 0 and len(events) < MAX_ROUNDS:
        speed0 = stat(0, 'speed')
        if random.randrange(1, speed0 + stat(1, 'speed') + 1) <= speed0:
            attacker = 0
        else:
            attacker = 1
        defender = 1 - attacker
        me = fighters[attacker]
        them = fighters[defender]
        event = {'attacker': attacker, 'kind': 'hit', 'move': None, 'hits': [], 'heal': 0, 'shieldGain': 0,
                 'burn': 0, 'applied': [], 'ended': []}

        frozen = startTurn(attacker, event)
        if hp[attacker] == 0:
            event['kind'] = 'burnedOut'
        elif frozen:
            event['kind'] = 'frozen'
        else:
            mp[attacker] = min(me['maxMP'], mp[attacker] + manaGain(me['mana']))
            move = chooseMove(attacker)
            if move is not None:
                mp[attacker] -= moveCost(move)
                event['kind'] = 'move'
                event['move'] = move
                # blocks happen in order. Fights skip blocks they don't know
                for block in move['blocks']:
                    action = blockActions.get(block['effect'])
                    if action is not None:
                        action(attacker, block, event)
            else:
                strike(event, stat(attacker, 'attack'), canDodge=True)
                if event['hits'][0]['dodged']:
                    event['kind'] = 'dodge'
                elif event['hits'][0]['crit']:
                    event['kind'] = 'crit'

        endTurn(event)
        # getting hit builds a little mana too
        if any(not hit['dodged'] for hit in event['hits']):
            mp[defender] = min(them['maxMP'], mp[defender] + 2)
        event['damage'] = sum(hit['damage'] for hit in event['hits'])
        event['blocked'] = sum(hit['blocked'] for hit in event['hits'])
        event['hp'] = list(hp)
        event['mp'] = list(mp)
        event['shield'] = list(shield)
        event['statuses'] = [[dict(status) for status in statuses[i]] for i in (0, 1)]
        events.append(event)

    if hp[0] > hp[1]:
        winner = 0
    elif hp[1] > hp[0]:
        winner = 1
    else:
        winner = None

    return {
        'fighters': fighters,
        'events': events,
        'winner': winner,
        'knockout': hp[0] == 0 or hp[1] == 0,
    }
