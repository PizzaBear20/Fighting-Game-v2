import tkinter as tk
from tkinter import ttk

from core.battle import Battle, runChance
from core.moves import describeMove, moveColor
from ui import theme
from ui.fight import FightScene


# A battle the player controls, against a wild enemy on an Adventure. Each time it's the
# fighter's turn the player picks Attack, a special move, Defend or Run; the enemy's turns are
# picked by the AI. Every turn is played with the same animations as an auto fight (FightScene).
# The battle rules are core/battle.py's Battle; this window only shows them and passes clicks on
class BattleWindow(FightScene):
    SPEED = 1.5           # animations play this much faster than normal
    ENEMY_THINK = 450     # pause before the enemy acts, in milliseconds
    MOVE_COLUMNS = 2      # special move buttons are laid out in this many columns
    CLOSE_MESSAGE = "Finish the battle first, or try to Run."

    # character is the fighter, enemy the wild enemy (a Character from core/enemies.py).
    # startHP/startMP are what the fighter has on the adventure. onFinish(result) is called once,
    # when the battle is over, with Battle.result(); it returns the Adventure's "battle" event
    # (from Adventure.finishBattle) so the window can show what the player got
    def __init__(self, parent, character, enemy, startHP, startMP, onFinish, rare=False):
        self.character = character
        self.enemy = enemy
        self.rare = rare
        self.onFinish = onFinish
        self.battle = Battle(character, enemy, startHP=[startHP, None], startMP=[startMP, None], maxTurns=None)
        self.buildWindow(parent, f"{character.name} vs a wild {enemy.name}",
                         [f"{character.name}  Lv {character.level}", f"{enemy.name}  Lv {enemy.level}"])

    # Builds the window around self.battle and starts playStart(). titles are what the health
    # bars call each side
    def buildWindow(self, parent, title, titles):
        self.finished = False
        self.window = tk.Toplevel(parent)
        self.window.title(title)
        self.window.resizable(False, False)
        self.window.configure(bg=theme.BG)
        # the battle has to be finished (or run away from) before the window can close
        self.window.protocol("WM_DELETE_WINDOW", self.onCloseClick)
        self.window.bind("<Destroy>", self.onDestroy)

        self.setupScene(self.window, self.battle.fighters)
        self.titles = titles
        self.drawHealthBars()
        self.canvas.grid(row=0, column=0, columnspan=2)

        # what the player can do, on the left
        actionBox, actionBody = theme.panel(self.window)
        actionBox.grid(row=1, column=0, sticky="nsew", padx=(12, 6), pady=(8, 12))
        self.prompt = theme.label(actionBody, "", font=theme.BOLD_FONT, anchor="w")
        self.prompt.pack(fill="x")
        self.choices = tk.Frame(actionBody, bg=theme.PANEL)
        self.choices.pack(fill="both", expand=True, pady=(6, 0))
        self.message = theme.label(actionBody, "", fg=theme.MUTED, font=theme.SMALL_FONT, anchor="w",
                                   justify="left", wraplength=360)
        self.message.pack(fill="x", pady=(6, 0))

        # the log, on the right
        self.logText = theme.textBox(self.window, height=12, width=46)
        self.logText.config(font=theme.SMALL_FONT)
        self.logText.grid(row=1, column=1, sticky="nsew", padx=(6, 12), pady=(8, 12))

        # the rest of the game waits until the battle is done
        self.window.transient(parent.winfo_toplevel())
        self.grab()

        self.animation = self.playStart()
        self.step()

    def animationSpeed(self):
        return self.SPEED

    # ---------- the player's choices ----------

    # Shows the buttons for everything the fighter on this side can do this turn
    def showChoices(self, side=0):
        self.clearChoices()
        battle = self.battle
        name = battle.fighters[side]['name']
        self.prompt.config(text=self.choicePrompt(side), fg=theme.TEXT)
        hp, mp, losesTurn = battle.turnPreview(side)
        actions = battle.availableActions(side)

        basics = tk.Frame(self.choices, bg=theme.PANEL)
        basics.pack(fill="x")
        moves = []
        for action in actions:
            if action['kind'] == 'move':
                moves.append(action)
                continue
            text = action['name']
            style = "TButton"
            if action['kind'] == 'attack':
                style = "Fight.TButton"
            elif action['kind'] == 'run':
                chance = runChance(battle.stat(side, 'speed'), battle.stat(1 - side, 'speed'))
                text = f"Run ({round(chance * 100)}%)"
            ttk.Button(basics, text=text, style=style,
                       command=lambda action=action: self.onActionClick(side, action)).pack(side="left", padx=(0, 6))

        if moves:
            theme.label(self.choices, f"Special moves  ·  {mp} MP this turn", fg=theme.MUTED,
                        font=theme.HEADING_FONT, anchor="w").pack(fill="x", pady=(10, 2))
            grid = tk.Frame(self.choices, bg=theme.PANEL)
            grid.pack(fill="x")
            for number, action in enumerate(moves):
                self.addMoveChoice(grid, action, number, side)
        else:
            theme.label(self.choices, f"{name} has no special moves yet. Make some in the Move Creator.",
                        fg=theme.MUTED, font=theme.SMALL_FONT, anchor="w").pack(fill="x", pady=(10, 0))

    # One special move: a button with its name and mana cost, and what it does underneath.
    # Moves the fighter can't afford are greyed out
    def addMoveChoice(self, grid, action, number, side):
        cell = tk.Frame(grid, bg=theme.PANEL_LIGHT, padx=8, pady=6)
        cell.grid(row=number // self.MOVE_COLUMNS, column=number % self.MOVE_COLUMNS, sticky="nsew", padx=(0, 6), pady=3)
        grid.columnconfigure(number % self.MOVE_COLUMNS, weight=1, uniform="moves")
        button = ttk.Button(cell, text=f"★ {action['name']}  ·  {action['cost']} MP", style="Accent.TButton",
                            command=lambda: self.onActionClick(side, action))
        button.pack(anchor="w")
        about = describeMove(action['move'])
        if action['affordable']:
            color = moveColor(action['move'], theme.TEXT)
        else:
            button.state(["disabled"])
            about = f"Needs {action['cost']} MP. " + about
            color = theme.MUTED
        theme.label(cell, about, fg=color, font=(theme.FONT, 10), anchor="w", justify="left",
                    wraplength=170).pack(fill="x", pady=(3, 0))

    def choicePrompt(self, side):
        return f"What will {self.battle.fighters[side]['name']} do?"

    def clearChoices(self):
        for widget in self.choices.winfo_children():
            widget.destroy()

    def onActionClick(self, side, action):
        if self.afterId is not None or self.battle.whoseTurn() != side:
            return
        self.clearChoices()
        self.message.config(text="", fg=theme.MUTED)
        self.animation = self.playTurns(action)
        self.step()

    # ---------- playing the battle ----------

    def playStart(self):
        yield from self.playWalkIn()
        if self.rare:
            self.announce(f"A RARE {self.enemy.name.upper()}!", theme.GOLD)
        else:
            self.announce(f"A wild {self.enemy.name} appears!")
        yield 1200
        yield from self.playIntro(f"{self.character.name}  VS  {self.enemy.name}")
        yield from self.playTurns()

    # Plays the player's action (if there is one), then every turn after it until it's the
    # player's turn again (when the buttons come back) or the battle is over
    def playTurns(self, action=None):
        battle = self.battle
        if action is not None:
            yield from self.playEvent(battle.takeTurn(0, action))
        while not battle.isOver():
            side = battle.whoseTurn()
            if side == 0:
                if battle.availableActions(0):
                    self.showChoices()
                    return
                # frozen or burned out: the turn passes by itself
                event = battle.takeTurn(0, None)
            else:
                self.prompt.config(text=f"{self.enemy.name} is making a move...", fg=theme.MUTED)
                yield self.ENEMY_THINK
                event = battle.takeTurn(1, battle.chooseAction(1))
            yield from self.playEvent(event)
        yield from self.playEnding()

    def playEnding(self):
        result = self.battle.result()
        if result['fled'] == 0:
            yield from self.playRunAway(0)
            self.announce("GOT AWAY!", self.DODGE_COLOR)
        elif result['knockout']:
            yield from self.playKnockout(1 - result['winner'])
            self.showFinalPoses(self.battle.events, result['winner'], True)
            if result['winner'] == 0:
                self.announce(f"{self.character.name} WINS!")
            else:
                self.announce(f"{self.character.name} is knocked out!", self.RED_TEXT)
        yield 400
        self.finish()

    # Hands the result to the adventure and shows what happened and what the fighter got
    def finish(self):
        if self.finished:
            return
        self.finished = True
        event = self.onFinish(self.battle.result())
        self.log(event['text'])
        self.clearChoices()
        if event['outcome'] == 'won':
            self.prompt.config(text=f"Victory! +{event['xp']} XP", fg=theme.GOLD)
        elif event['outcome'] == 'lost':
            self.prompt.config(text="Defeated...", fg=theme.RED)
        else:
            self.prompt.config(text="Escaped safely.", fg=theme.TEXT)
        self.message.config(text=event['text'], fg=theme.MUTED)
        if event['levelsGained']:
            self.showLevelUp(0, self.character, event['text'])
        ttk.Button(self.choices, text="Continue", style="Gold.TButton", command=self.close).pack(anchor="w", pady=(4, 0))

    # LEVEL UP! over the fighter on this side, and what they got under the prompt
    def showLevelUp(self, side, character, text):
        self.canvas.create_text(self.homeX[side], self.GROUND - 200, text="LEVEL UP!", fill=theme.GOLD,
                                font=("Helvetica", 20, "bold"), tags="levelUp")
        points = f"{character.statPoints} stat point{'s' if character.statPoints != 1 else ''}"
        self.message.config(text=f"{text}\n{character.name} is now level {character.level} and has "
                                 f"{points} to spend on the Characters screen.", fg=theme.GOLD)

    # Keeps clicks out of the rest of the game. A window can only grab once it's on screen
    def grab(self):
        if not self.window.winfo_exists():
            return
        try:
            self.window.grab_set()
        except tk.TclError:
            self.window.after(50, self.grab)

    # ---------- closing ----------

    def onCloseClick(self):
        if self.finished:
            self.close()
        else:
            self.window.bell()
            self.message.config(text=self.CLOSE_MESSAGE, fg=theme.RED)

    def close(self):
        self.stopAnimation()
        self.window.grab_release()
        self.window.destroy()

    # If the window goes away some other way (the game closing), stop the animation timer
    def onDestroy(self, event):
        if event.widget is self.window:
            self.stopAnimation()


# A duel on an Adventure between two players' fighters, on one computer. Each round both players
# pick their action in secret: the first player picks, their pick is hidden, and the screen asks the
# second player to take over and pick theirs. Then the round plays out, the faster fighter first
# (Battle.takeRound). There's no running away from a duel; it ends with a knockout (or on HP if it
# goes on for Battle's MAX_ROUNDS turns)
class DuelWindow(BattleWindow):
    CLOSE_MESSAGE = "Finish the duel first."

    # characters is [challenger, challenged] and players is who controls each one. startHP and
    # startMP are what each has on the adventure. onFinish(result) is called once, when the duel is
    # over, with Battle.result(); it returns the Adventure's "duel" event (Adventure.finishDuel)
    def __init__(self, parent, characters, players, startHP, startMP, onFinish):
        self.duelists = list(characters)
        self.players = list(players)
        self.onFinish = onFinish
        self.picks = [None, None]   # each side's hidden pick this round
        self.choosing = None        # the side whose buttons are showing
        self.battle = Battle(characters[0], characters[1], startHP=list(startHP), startMP=list(startMP), canRun=False)
        self.buildWindow(parent, f"Duel: {characters[0].name} vs {characters[1].name}",
                         [f"{character.name}  Lv {character.level}  ·  {player}"
                          for character, player in zip(characters, players)])

    # ---------- the hidden picks ----------

    def choicePrompt(self, side):
        return f"{self.players[side]}, pick {self.battle.fighters[side]['name']}'s move"

    def showChoices(self, side=0):
        super().showChoices(side)
        self.choosing = side
        self.message.config(text=f"{self.players[1 - side]}, no peeking!", fg=theme.MUTED)

    # The first side from this one on that has something to pick this round (fighters who are
    # frozen or burned out don't), or None
    def nextPicker(self, side):
        for i in range(side, 2):
            if self.battle.availableActions(i):
                return i
        return None

    # Asks this side for their pick. If the other side already picked, their pick is hidden and the
    # screen first asks to hand over, so the next player doesn't see the buttons until they're ready
    def askForPick(self, side):
        if self.picks[1 - side] is None:
            self.showChoices(side)
            return
        self.choosing = None
        self.clearChoices()
        player = self.players[side]
        self.prompt.config(text=f"{player}, pick your move", fg=theme.GOLD)
        self.message.config(text=f"{self.players[1 - side]}'s move is locked in and hidden. Pass it to {player}.",
                            fg=theme.MUTED)
        ttk.Button(self.choices, text=f"I'm {player}, show my moves", style="Gold.TButton",
                   command=lambda: self.showChoices(side)).pack(anchor="w")

    def onActionClick(self, side, action):
        if self.afterId is not None or side != self.choosing:
            return
        self.choosing = None
        self.picks[side] = action
        self.clearChoices()
        nextSide = self.nextPicker(side + 1)
        if nextSide is not None:
            self.askForPick(nextSide)
            return
        self.message.config(text="", fg=theme.MUTED)
        self.animation = self.playRounds(picked=True)
        self.step()

    # ---------- playing the duel ----------

    def playStart(self):
        yield from self.playWalkIn()
        self.announce("DUEL!", theme.GOLD)
        yield 1000
        yield from self.playIntro(f"{self.duelists[0].name}  VS  {self.duelists[1].name}")
        yield from self.playRounds()

    # Plays the round both sides just picked for (if picked), then asks for the next round's picks.
    # If neither fighter can act (both frozen), that round plays by itself
    def playRounds(self, picked=False):
        battle = self.battle
        if picked:
            self.prompt.config(text="Both moves are in!", fg=theme.TEXT)
            for event in battle.takeRound(self.picks):
                yield from self.playEvent(event)
        while not battle.isOver():
            self.picks = [None, None]
            side = self.nextPicker(0)
            if side is not None:
                self.askForPick(side)
                return
            for event in battle.takeRound(self.picks):
                yield from self.playEvent(event)
        yield from self.playEnding()

    def playEnding(self):
        result = self.battle.result()
        winner = result['winner']
        if result['knockout'] and winner is not None:
            yield from self.playKnockout(1 - winner)
        else:
            self.announce("TIME!", self.RED_TEXT)
            yield 900
        self.showFinalPoses(self.battle.events, winner, result['knockout'])
        if winner is None:
            self.announce("DRAW!", "#cfd3e6")
        else:
            self.announce(f"{self.duelists[winner].name} WINS!")
        yield 400
        self.finish()

    # Hands the result to the adventure and shows who won and what they got
    def finish(self):
        if self.finished:
            return
        self.finished = True
        self.choosing = None
        event = self.onFinish(self.battle.result())
        self.log(event['text'])
        self.clearChoices()
        if event['winner'] is None:
            self.prompt.config(text="A draw!", fg=theme.TEXT)
        else:
            self.prompt.config(text=f"{event['winner']} wins! +{event['xp']} XP", fg=theme.GOLD)
        self.message.config(text=event['text'], fg=theme.MUTED)
        if event['levelsGained']:
            side = 0 if self.duelists[0].name == event['winner'] else 1
            self.showLevelUp(side, self.duelists[side], event['text'])
        ttk.Button(self.choices, text="Continue", style="Gold.TButton", command=self.close).pack(anchor="w", pady=(4, 0))
