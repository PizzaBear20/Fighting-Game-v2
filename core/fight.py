from core.battle import Battle

# The rules of a battle (and all the battle numbers) live in core/battle.py.
# This file is the auto fight: the AI picks for both sides. The Characters screen uses it, and so
# do Adventure battles and duels.

# Works out the whole fight ahead of time. The fight window then plays it back as an animation.
# Each round one fighter takes a turn. An event in the list says what happened that turn.
# startHP and startMP are [side 0, side 1] like Battle's (None for full HP / no mana), so an
# Adventure fighter can start hurt
def simulateFight(character1, character2, startHP=None, startMP=None):
    battle = Battle(character1, character2, startHP=startHP, startMP=startMP)
    while not battle.isOver():
        side = battle.whoseTurn()
        battle.takeTurn(side, battle.chooseAction(side))
    return battle.result()
