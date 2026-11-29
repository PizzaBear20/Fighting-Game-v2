from core.battle import Battle

# The rules of a battle (and all the battle numbers) live in core/battle.py.
# This file is the auto fight used by the Characters screen: the AI picks for both sides.

# Works out the whole fight ahead of time. The fight window then plays it back as an animation.
# Each round one fighter takes a turn. An event in the list says what happened that turn
def simulateFight(character1, character2):
    battle = Battle(character1, character2)
    while not battle.isOver():
        side = battle.whoseTurn()
        battle.takeTurn(side, battle.chooseAction(side))
    return battle.result()
