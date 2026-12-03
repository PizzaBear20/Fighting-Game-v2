import tkinter as tk

from core.fight import simulateFight
from ui import theme
from ui.fight import FightWindow


# An Adventure fight: worked out up front by core/fight.py with the AI on both sides (starting from
# the fighters' adventure HP and mana), then played back like a Characters-screen fight. The
# result only goes to the adventure (onFinish) once the fight has been watched, skipped or closed,
# and until then the window keeps clicks out of the rest of the game so the map can't change
# under it. BattleWindow (wild enemies) and DuelWindow (players' fighters) are built on this
class AdventureFightWindow(FightWindow):
    # Keeps clicks out of the rest of the game. A window can only grab once it's on screen
    def holdFocus(self, parent):
        self.window.transient(parent.winfo_toplevel())
        self.grab()

    def grab(self):
        if not self.window.winfo_exists():
            return
        try:
            self.window.grab_set()
        except tk.TclError:
            self.window.after(50, self.grab)

    # Hands the result to the adventure once, then shows what happened and any level up.
    # onFinish(result) returns the Adventure's event (finishBattle or finishDuel)
    def recordResult(self):
        if self.recorded:
            return
        self.recorded = True
        event = self.onFinish(self.result)
        if not self.window.winfo_exists():
            return
        self.log(event['text'])
        side = self.levelUpSide(event)
        if side is not None:
            character = self.characters[side]
            self.canvas.create_text(self.homeX[side], self.GROUND - 190, text="LEVEL UP!", fill=theme.GOLD,
                                    font=("Helvetica", 18, "bold"), tags="temp")
            points = f"{character.statPoints} stat point{'s' if character.statPoints != 1 else ''}"
            self.log(f"{character.name} is now level {character.level} and has {points} to spend "
                     f"on the Characters screen.")

    # The side that levelled up from this fight, or None
    def levelUpSide(self, event):
        return None


# A fight with an enemy NPC. The fighter is side 0
class BattleWindow(AdventureFightWindow):
    # character is the fighter, enemy the NPC (a Character from core/enemies.py). startHP/startMP
    # are what the fighter has on the adventure. rematch is True if they've beaten this NPC before.
    # onFinish(result) is called once with the fight's result and returns Adventure.finishBattle's event
    def __init__(self, parent, character, enemy, startHP, startMP, onFinish, rare=False, rematch=False):
        self.characters = [character, enemy]
        self.enemy = enemy
        self.rare = rare
        self.rematch = rematch
        self.onFinish = onFinish
        result = simulateFight(character, enemy, startHP=[startHP, None], startMP=[startMP, None])
        self.buildWindow(parent, result, f"{character.name} vs {enemy.name}")
        self.holdFocus(parent)

    def barTitles(self):
        return [f"{character.name}  Lv {character.level}" for character in self.characters]

    def playOpening(self):
        if self.rematch:
            self.announce("REMATCH!")
        elif self.rare:
            self.announce(f"A RARE {self.enemy.name.upper()}!", theme.GOLD)
        else:
            self.announce(f"{self.enemy.name} blocks the way!")
        yield 1200
        yield from super().playOpening()

    def levelUpSide(self, event):
        return 0 if event['levelsGained'] else None


# A duel between two players' fighters. The challenger is side 0
class DuelWindow(AdventureFightWindow):
    # characters is [challenger, challenged] and players is who owns each one. startHP and startMP
    # are what each has on the adventure. onFinish(result) is called once with the fight's result
    # and returns Adventure.finishDuel's event
    def __init__(self, parent, characters, players, startHP, startMP, onFinish):
        self.characters = list(characters)
        self.players = list(players)
        self.onFinish = onFinish
        result = simulateFight(characters[0], characters[1], startHP=list(startHP), startMP=list(startMP))
        self.buildWindow(parent, result, f"Duel: {characters[0].name} vs {characters[1].name}")
        self.holdFocus(parent)

    def barTitles(self):
        return [f"{character.name}  Lv {character.level}  ·  {player}"
                for character, player in zip(self.characters, self.players)]

    def playOpening(self):
        self.announce("DUEL!", theme.GOLD)
        yield 1000
        yield from super().playOpening()

    def levelUpSide(self, event):
        if not event['levelsGained']:
            return None
        return 0 if self.characters[0].name == event['winner'] else 1
