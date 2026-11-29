import math
import os
import random
import tkinter as tk
from tkinter import ttk, messagebox

from core.character import Character, ATTRIBUTE_CHOICES, STAT_NAMES, cleanAttribute, UNASSIGNED
from core.leveling import describeRewards, nextSlotLevel, xpToNextLevel
from core.moves import BLOCKS, describeMove, moveCost, movePoints
from core.players import ownerChoices
from core.save import saveGame, loadGame, SaveFileError
from ui import theme
from ui.adventure import AdventureScreen
from ui.campaign import CampaignScreen
from ui.customize import CustomizeWindow
from ui.drawing import drawArena, drawFighter, darker, readable
from ui.fight import FightWindow
from ui.menu import MainMenu
from ui.movecreator import MoveCreatorWindow
from ui.players import PlayersWindow
from ui.pvp import PvPScreen

MAX_NAME_LENGTH = 16

# Dictionary of name -> Character
characters = {}

# Player names (the brothers who own the fighters)
players = []

# History list (oldest first)
history = []

# Name of the character shown on the fighter card
selectedName = None

# The Adventure being played (core/adventure.py), or None
adventure = None

# The frame filling the window right now (the menu, the Characters screen or a game mode)
currentScreen = None


# ---------- saving and loading ----------

def save():
    global adventure
    # fighters deleted or given away on the Characters screen leave the adventure
    if adventure is not None and not adventure.sync(characters, players):
        adventure = None
    saveGame(characters, players, history, adventure)

def load():
    global adventure
    try:
        loadedCharacters, loadedPlayers, loadedHistory, adventure = loadGame()
    except SaveFileError as error:
        messagebox.showwarning("Save file problem", f"Your save file couldn't be read ({error}).\n\n"
                               f"It was renamed to {os.path.basename(error.brokenFile)} and a new game was started.")
        return
    characters.update(loadedCharacters)
    players.extend(loadedPlayers)
    history.extend(loadedHistory)


# ---------- helpers ----------

# Names sorted from strongest to weakest
def rankedNames():
    return sorted(characters, key=lambda name: characters[name].powerLevel(), reverse=True)

def rankOf(name):
    return rankedNames().index(name) + 1

def setStatus(text, color=theme.TEXT):
    statusLabel.config(text=text, fg=color)

def selectedCharacter():
    if selectedName in characters:
        return characters[selectedName]
    return None

def selectCharacter(name):
    global selectedName
    selectedName = name
    drawRoster()
    updateCard()


# ---------- roster (left) ----------

ROW_HEIGHT = 76
ALL_PLAYERS = "All players"

# The ranked names that pass the roster's player filter
def visibleNames():
    owner = rosterFilter.get()
    if owner == ALL_PLAYERS:
        return rankedNames()
    return [name for name in rankedNames() if characters[name].owner == owner]

def drawRoster():
    rosterCanvas.delete("all")
    width = int(rosterCanvas.cget("width"))
    ranks = rankedNames()
    names = visibleNames()
    if not characters:
        rosterCanvas.create_text(width / 2, 60, text="No fighters yet.\nCreate one below!", fill=theme.MUTED,
                                 font=theme.BODY_FONT, justify="center")
    elif not names:
        message = "No unassigned fighters." if rosterFilter.get() == UNASSIGNED else f"{rosterFilter.get()} has no fighters yet."
        rosterCanvas.create_text(width / 2, 60, text=message, fill=theme.MUTED, font=theme.BODY_FONT,
                                 justify="center", width=width - 24)
    for index, name in enumerate(names):
        character = characters[name]
        top = index * ROW_HEIGHT
        selected = name == selectedName
        background = theme.PANEL_LIGHT if selected else theme.PANEL
        rosterCanvas.create_rectangle(0, top, width, top + ROW_HEIGHT - 2, fill=background, outline="")
        if selected:
            rosterCanvas.create_rectangle(0, top, 4, top + ROW_HEIGHT - 2, fill=readable(character.look["bodyColor"]), outline="")
        drawFighter(rosterCanvas, 44, top + 68, character.look, scale=0.42, tag="mini", shadow=darker(background, 0.25))
        rosterCanvas.create_text(86, top + 20, text=name, anchor="w", fill=theme.TEXT, font=theme.BOLD_FONT)
        details = f"#{ranks.index(name) + 1}  ·  Power {character.powerLevel()}"
        if character.specialMoves:
            details += f"  ·  ★{len(character.specialMoves)}"
        rosterCanvas.create_text(86, top + 40, text=details, anchor="w", fill=theme.MUTED, font=theme.SMALL_FONT)
        ownerColor = theme.MUTED if character.owner == UNASSIGNED else theme.BLUE
        rosterCanvas.create_text(86, top + 58, text=f"👤 {character.owner}", anchor="w", fill=ownerColor, font=theme.SMALL_FONT)
        levelText = f"Lv {character.level}" + ("  +" if character.statPoints else "")
        rosterCanvas.create_text(width - 12, top + 58, text=levelText, anchor="e", fill=theme.GOLD, font=theme.BOLD_FONT)
        drawXPBar(rosterCanvas, 86, top + 68, width - 12, 3, character, background)
        rosterCanvas.create_line(12, top + ROW_HEIGHT - 1, width - 12, top + ROW_HEIGHT - 1, fill=theme.BORDER)
    rosterCanvas.config(scrollregion=(0, 0, width, max(len(names) * ROW_HEIGHT, 1)))

def rosterNameAt(event):
    index = int(rosterCanvas.canvasy(event.y) // ROW_HEIGHT)
    names = visibleNames()
    if 0 <= index < len(names):
        return names[index]
    return None

def onRosterClick(event):
    name = rosterNameAt(event)
    if name:
        selectCharacter(name)

def onRosterDoubleClick(event):
    name = rosterNameAt(event)
    if name:
        selectCharacter(name)
        onCustomizeClick()

def onRosterScroll(event):
    rosterCanvas.yview_scroll(-1 * event.delta, "units")

def onRosterFilterSelected(event=None):
    # new fighters go to the player you're looking at
    if rosterFilter.get() != ALL_PLAYERS:
        newOwnerChoice.set(rosterFilter.get())
    rosterCanvas.yview_moveto(0)
    drawRoster()

def onCreateCharacterClick(event=None):
    name = createCharacterEntry.get().strip()
    if name == "":
        messagebox.showerror("Error", "Type a name for the new character")
        return
    if len(name) > MAX_NAME_LENGTH:
        messagebox.showerror("Error", f"Names can be at most {MAX_NAME_LENGTH} letters long")
        return
    if name in characters:
        messagebox.showerror("Error", f"There is already a character named '{name}'")
        return
    owner = newOwnerChoice.get()
    character = Character(name, owner)
    character.stats()
    characters[name] = character
    createCharacterEntry.delete(0, tk.END)
    # make sure the new fighter isn't hidden by the roster filter
    if rosterFilter.get() not in (ALL_PLAYERS, owner):
        rosterFilter.set(ALL_PLAYERS)
    selectCharacter(name)
    refreshAll()
    team = "" if owner == UNASSIGNED else f" for {owner}"
    setStatus(f"{name} joined the roster{team}! Click Customize Look to change how they look.", theme.GREEN)


# ---------- players ----------

# Keeps the player dropdowns up to date. Anything set to a player who is gone goes back to a default
def updatePlayerChoices():
    owners = ownerChoices(players)
    rosterFilter.config(values=[ALL_PLAYERS] + owners)
    if rosterFilter.get() not in owners:
        rosterFilter.set(ALL_PLAYERS)
    newOwnerChoice.config(values=owners)
    if newOwnerChoice.get() not in owners:
        newOwnerChoice.set(owners[0])
    ownerChoice.config(values=owners)

def onPlayersClick():
    def onChange(message):
        refreshAll()
        setStatus(message, theme.GREEN)
    PlayersWindow(root, players, characters, onChange)


# ---------- fighter card (middle) ----------

PORTRAIT_WIDTH = 210
PORTRAIT_HEIGHT = 260
PORTRAIT_GROUND = 228
STATS = [("Health", "health"), ("Strength", "strength"), ("Speed", "speed"), ("Mana", "mana"), ("Battle IQ", "battleIQ"), ("Defense", "defense")]
portraitPhase = 0

def drawPortrait():
    portraitCanvas.delete("portrait")
    character = selectedCharacter()
    if character is None:
        portraitCanvas.create_text(PORTRAIT_WIDTH / 2, PORTRAIT_HEIGHT / 2 - 20, text="?", fill=theme.MUTED,
                                   font=(theme.FONT, 64, "bold"), tags="portrait")
        return
    # a gentle bounce so the fighter looks ready to go
    bounce = round(math.sin(portraitPhase / 4) * 2)
    drawFighter(portraitCanvas, PORTRAIT_WIDTH / 2, PORTRAIT_GROUND + bounce, character.look, scale=1.25, tag="portrait",
                shadow="#262a40")

def animatePortrait():
    global portraitPhase, portraitAnimation
    portraitPhase += 1
    drawPortrait()
    portraitAnimation = root.after(90, animatePortrait)

# A bar showing how far the fighter is towards their next level
def drawXPBar(canvas, left, top, right, height, character, background=theme.PANEL_LIGHT):
    canvas.create_rectangle(left, top, right, top + height, fill=darker(background, 0.3), outline="")
    fillRight = left + (right - left) * character.xp / xpToNextLevel(character.level)
    if fillRight > left:
        canvas.create_rectangle(left, top, fillRight, top + height, fill=theme.GOLD, outline="")

def drawLevel():
    levelCanvas.delete("all")
    character = selectedCharacter()
    if character is None:
        return
    width = int(levelCanvas.cget("width"))
    levelCanvas.create_text(0, 9, text=f"Level {character.level}", anchor="w", fill=theme.GOLD, font=theme.BOLD_FONT)
    if character.statPoints:
        points = f"{character.statPoints} stat point{'s' if character.statPoints != 1 else ''} to spend"
        levelCanvas.create_text(68, 9, text=f"·  {points}", anchor="w", fill=theme.GREEN, font=theme.SMALL_FONT)
    levelCanvas.create_text(width, 9, text=f"{character.xp} / {xpToNextLevel(character.level)} XP", anchor="e",
                            fill=theme.MUTED, font=theme.SMALL_FONT)
    drawXPBar(levelCanvas, 0, 20, width, 6, character)

def drawStatBars():
    statsCanvas.delete("all")
    character = selectedCharacter()
    if character is None:
        return
    width = int(statsCanvas.cget("width"))
    biggest = 20
    for other in characters.values():
        for label, stat in STATS:
            biggest = max(biggest, getattr(other, stat))
    for index, (label, stat) in enumerate(STATS):
        y = 14 + index * 26
        value = getattr(character, stat)
        barLeft = 84
        barRight = width - 62
        statsCanvas.create_text(0, y, text=label, anchor="w", fill=theme.MUTED, font=theme.SMALL_FONT)
        statsCanvas.create_rectangle(barLeft, y - 5, barRight, y + 5, fill=theme.PANEL_LIGHT, outline="")
        fillRight = barLeft + (barRight - barLeft) * value / biggest
        statsCanvas.create_rectangle(barLeft, y - 5, fillRight, y + 5, fill=theme.STAT_COLORS[stat], outline="")
        statsCanvas.create_text(width - 26, y, text=str(value), anchor="e", fill=theme.TEXT, font=theme.BOLD_FONT)
        # a + button for spending stat points from level ups
        if character.statPoints:
            plusTag = f"plus_{stat}"
            statsCanvas.create_rectangle(width - 20, y - 10, width, y + 10, fill=theme.GREEN, outline="", tags=plusTag)
            statsCanvas.create_text(width - 10, y, text="+", fill=theme.BG, font=theme.BOLD_FONT, tags=plusTag)
            statsCanvas.tag_bind(plusTag, "<Button-1>", lambda event, stat=stat: onSpendStatPoint(stat))
            statsCanvas.tag_bind(plusTag, "<Enter>", lambda event: statsCanvas.config(cursor="hand2"))
            statsCanvas.tag_bind(plusTag, "<Leave>", lambda event: statsCanvas.config(cursor=""))

def onSpendStatPoint(stat):
    character = selectedCharacter()
    if character is None or not character.statPoints:
        return
    character.spendStatPoints(stat)
    statsCanvas.config(cursor="")
    refreshAll()
    left = f"{character.statPoints} point{'s' if character.statPoints != 1 else ''} left" if character.statPoints else "all points spent"
    setStatus(f"{character.name} put a stat point into {STAT_NAMES[stat]} ({left}).", theme.GREEN)

def updateCard():
    character = selectedCharacter()
    cardButtons = [customizeButton, newMoveButton, trainButton, trainTenButton, deleteButton]
    if character is None:
        nameLabel.config(text="No fighter selected", fg=theme.TEXT)
        subtitleLabel.config(text="Create a fighter to get started")
        ownerChoice.set("")
        ownerChoice.state(["disabled"])
        movesInfoLabel.config(text="")
        theme.setText(movesText, [])
        for button in cardButtons:
            button.state(["disabled"])
    else:
        nameLabel.config(text=character.name, fg=readable(character.look["bodyColor"]))
        subtitleLabel.config(text=f"Power Level {character.powerLevel()}  ·  Rank #{rankOf(character.name)} of {len(characters)}")
        ownerChoice.set(character.owner)
        ownerChoice.state(["!disabled", "readonly"])
        movesInfo = f"{len(character.specialMoves)}/{character.moveSlots()} slots  ·  {character.moveBudget()} pt budget"
        slotLevel = nextSlotLevel(character.level)
        if slotLevel is not None:
            movesInfo += f"  ·  next slot at Lv {slotLevel}"
        movesInfoLabel.config(text=movesInfo)
        if character.specialMoves:
            lines = []
            for index, move in enumerate(character.specialMoves):
                lines.append((f"★ {move['name']}", ("name", f"edit{index}")))
                lines.append(("   ", ""))
                lines.append(("✎ Edit", ("link", f"edit{index}")))
                lines.append(("   ", ""))
                lines.append(("✕ Delete", ("deleteLink", f"delete{index}")))
                lines.append(("\n", ""))
                firstBlock = move['blocks'][0]['effect'] if move['blocks'] else "muted"
                # moves from before levels can be over the budget. They still work
                overBudget = "  (over budget)" if movePoints(move) > character.moveBudget() else ""
                lines.append((f"   {movePoints(move)} pts{overBudget} · {moveCost(move)} MP · {describeMove(move)}\n", firstBlock))
                movesText.tag_bind(f"edit{index}", "<Button-1>", lambda event, index=index: onEditMoveClick(index))
                movesText.tag_bind(f"delete{index}", "<Button-1>", lambda event, index=index: onDeleteMoveClick(index))
            theme.setText(movesText, lines)
        else:
            theme.setText(movesText, [("No special moves yet. Click ✨ New Move to make one!", "muted")])
        for button in cardButtons:
            button.state(["!disabled"])
        # fighters from before levels can have more moves than slots
        if not character.hasFreeMoveSlot():
            newMoveButton.state(["disabled"])
    drawPortrait()
    drawLevel()
    drawStatBars()

def onCustomizeClick():
    character = selectedCharacter()
    if character is None:
        return
    def onSave():
        refreshAll()
        setStatus(f"Saved {character.name}'s new look!", theme.GREEN)
    CustomizeWindow(root, character, onSave)

def onNewMoveClick():
    character = selectedCharacter()
    if character is None:
        return
    if not character.hasFreeMoveSlot():
        setStatus(f"All of {character.name}'s move slots are full. Delete a move or level up for another slot.", theme.RED)
        return
    def onSave(move):
        refreshAll()
        setStatus(f"★ {character.name} created {move['name']}: {describeMove(move)}!", theme.GOLD)
    MoveCreatorWindow(root, character, onSave)

def onEditMoveClick(index):
    character = selectedCharacter()
    if character is None or index >= len(character.specialMoves):
        return
    oldName = character.specialMoves[index]["name"]
    def onSave(move):
        refreshAll()
        renamed = f" (now called {move['name']})" if move["name"] != oldName else ""
        setStatus(f"Saved changes to {oldName}{renamed}.", theme.GREEN)
    MoveCreatorWindow(root, character, onSave, index)

def onDeleteMoveClick(index):
    character = selectedCharacter()
    if character is None or index >= len(character.specialMoves):
        return
    name = character.specialMoves[index]["name"]
    if not messagebox.askyesno("Delete move", f"Delete {character.name}'s {name}? This can't be undone."):
        return
    character.deleteMove(index)
    refreshAll()
    setStatus(f"{character.name} forgot {name}.")

def onOwnerSelected(event=None):
    character = selectedCharacter()
    if character is None or ownerChoice.get() == character.owner:
        return
    character.owner = ownerChoice.get()
    refreshAll()
    setStatus(f"{character.name} now belongs to {character.owner}.", theme.GREEN)

def onTrainClick(times):
    character = selectedCharacter()
    if character is None:
        return
    attribute = cleanAttribute(trainAttribute.get())
    levelBefore = character.level
    message = character.trainMany(attribute, times)
    refreshAll()
    if character.level > levelBefore:
        setStatus("⬆ " + message, theme.GOLD)
    else:
        setStatus(message)

def onDeleteClick():
    character = selectedCharacter()
    if character is None:
        return
    if not messagebox.askyesno("Delete fighter", f"Delete {character.name}? This can't be undone."):
        return
    del characters[character.name]
    names = rankedNames()
    selectCharacter(names[0] if names else None)
    refreshAll()
    setStatus(f"{character.name} left the roster.")


# ---------- fight and training (right) ----------

MATCHUP_WIDTH = 330
MATCHUP_HEIGHT = 150
MATCHUP_GROUND = 122

def updateFightChoices():
    names = list(characters)
    for dropdown in (fighter1Choice, fighter2Choice):
        dropdown.config(values=names)
    if fighter1Choice.get() not in characters:
        fighter1Choice.set(names[0] if names else "")
    if fighter2Choice.get() not in characters or fighter2Choice.get() == fighter1Choice.get():
        others = [name for name in names if name != fighter1Choice.get()]
        fighter2Choice.set(others[0] if others else "")
    drawMatchup()

def drawMatchup():
    matchupCanvas.delete("fighters")
    for dropdown, x, facing in ((fighter1Choice, 85, 1), (fighter2Choice, MATCHUP_WIDTH - 85, -1)):
        name = dropdown.get()
        if name in characters:
            look = characters[name].look
            drawFighter(matchupCanvas, x, MATCHUP_GROUND, look, facing, scale=0.62, tag="fighters")
            matchupCanvas.create_text(x, MATCHUP_GROUND + 16, text=name, fill=readable(look["bodyColor"]),
                                      font=theme.BOLD_FONT, tags="fighters")
        else:
            matchupCanvas.create_text(x, MATCHUP_GROUND - 40, text="?", fill=theme.MUTED, font=(theme.FONT, 36, "bold"), tags="fighters")
    matchupCanvas.create_text(MATCHUP_WIDTH / 2 + 2, 62, text="VS", fill="#000000", font=(theme.FONT, 26, "bold"), tags="fighters")
    matchupCanvas.create_text(MATCHUP_WIDTH / 2, 60, text="VS", fill=theme.GOLD, font=(theme.FONT, 26, "bold"), tags="fighters")

def onRandomMatchupClick():
    if len(characters) < 2:
        messagebox.showerror("Error", "You need at least 2 fighters for a fight")
        return
    name1, name2 = random.sample(list(characters), 2)
    fighter1Choice.set(name1)
    fighter2Choice.set(name2)
    drawMatchup()

def onFightButtonClick():
    name1 = fighter1Choice.get()
    name2 = fighter2Choice.get()
    if len(characters) < 2:
        messagebox.showerror("Error", "You need at least 2 fighters for a fight")
        return
    if name1 not in characters or name2 not in characters:
        messagebox.showerror("Error", "Pick two fighters")
        return
    if name1 == name2:
        messagebox.showerror("Error", "A character can't fight themselves")
        return
    FightWindow(root, characters[name1], characters[name2], onFightFinished)

def onFightFinished(historyEvent, rewards):
    history.append(historyEvent)
    # the fight window stays open if you go back to the menu, so the Characters screen might be gone
    if not statusLabel.winfo_exists():
        save()
        return
    refreshAll()
    leveledUp = any(reward["levelsGained"] for reward in rewards)
    setStatus(("⬆ " if leveledUp else "") + f"{historyEvent}. {describeRewards(rewards)}", theme.GOLD)

def onTrainEveryoneClick():
    if not characters:
        messagebox.showerror("Error", "Create some fighters first")
        return
    try:
        times = int(trainEveryoneTimes.get())
    except ValueError:
        messagebox.showerror("Error", "Type how many times to train as a number")
        return
    if times < 1 or times > 100:
        messagebox.showerror("Error", "Train between 1 and 100 times")
        return
    attribute = cleanAttribute(trainEveryoneAttribute.get())
    leveled = []
    for character in characters.values():
        levelBefore = character.level
        character.trainMany(attribute, times)
        if character.level > levelBefore:
            leveled.append(f"{character.name} (Lv {character.level})")
    refreshAll()
    message = f"Everyone trained {times} time{'s' if times > 1 else ''} in {trainEveryoneAttribute.get()}."
    if leveled:
        message += " Level up! " + ", ".join(leveled) + "."
        setStatus("⬆ " + message, theme.GOLD)
    else:
        setStatus(message)

def updateHistory():
    if history:
        lines = [(f"• {event}\n", "newest" if index == 0 else "") for index, event in enumerate(reversed(history))]
    else:
        lines = [("No fights yet.", "muted")]
    theme.setText(historyText, lines)


# Redraws everything after something changes, then saves the game
def refreshAll():
    fightCount = len(history)
    countsLabel.config(text=f"{len(players)} player{'s' if len(players) != 1 else ''}  ·  {len(characters)} fighters  ·  "
                            f"{fightCount} fight{'s' if fightCount != 1 else ''}")
    updatePlayerChoices()
    drawRoster()
    updateCard()
    updateFightChoices()
    updateHistory()
    save()


# ---------- GUI ----------

# ---------- screens ----------

# Swaps what the window shows. makeScreen(parent) builds the new screen and returns its frame.
# The old screen is destroyed, so a screen should stop its own animations when its frame is destroyed
def showScreen(makeScreen):
    global currentScreen
    if currentScreen is not None:
        currentScreen.destroy()
    currentScreen = makeScreen(root)
    currentScreen.grid(row=0, column=0, sticky="nsew")

def showMenu():
    topFighters = [characters[name] for name in rankedNames()[:2]]
    subtitle = f"{len(characters)} fighter{'s' if len(characters) != 1 else ''}  ·  " \
               f"{len(players)} player{'s' if len(players) != 1 else ''}"
    buttons = [
        ("🗺  Adventure", "Menu.Accent.TButton", showAdventure),
        ("⚔  PvP", "Menu.Fight.TButton", lambda: showMode(PvPScreen)),
        ("📜  Campaign", "Menu.Gold.TButton", lambda: showMode(CampaignScreen)),
        ("👥  Characters", "Menu.TButton", lambda: showScreen(buildCharactersScreen)),
        ("Quit", "Menu.TButton", root.destroy),
    ]
    showScreen(lambda parent: MainMenu(parent, buttons, topFighters, subtitle).frame)

# Opens a game mode. ScreenClass(parent, onBack) builds it and keeps its widgets in .frame
def showMode(ScreenClass):
    showScreen(lambda parent: ScreenClass(parent, showMenu).frame)

# Adventure needs the roster and saves whenever something happens on the map
def showAdventure():
    showScreen(lambda parent: AdventureScreen(parent, showMenu, characters, players, adventure, onAdventureChange,
                                              onAdventureFight).frame)

# The Adventure screen calls this after every action, with the adventure (None once it's over)
def onAdventureChange(newAdventure):
    global adventure
    adventure = newAdventure
    save()


# A duel on the Adventure map goes into the fight history like any other fight. The Adventure
# screen saves (onAdventureChange) straight after
def onAdventureFight(historyEvent):
    history.append(historyEvent)


# ---------- GUI ----------

# Builds the roster/training/fight screen and returns its frame
def buildCharactersScreen(parent):
    # the callbacks above use these widgets, so they have to be globals
    global countsLabel, rosterFilter, rosterCanvas, createCharacterEntry, newOwnerChoice, portraitCanvas, nameLabel, \
        subtitleLabel, ownerChoice, levelCanvas, statsCanvas, movesInfoLabel, movesText, customizeButton, newMoveButton, deleteButton, trainAttribute, trainButton, trainTenButton, matchupCanvas, \
        fighter1Choice, fighter2Choice, trainEveryoneTimes, trainEveryoneAttribute, historyText, statusLabel, selectedName

    screen = tk.Frame(parent, bg=theme.BG)

    # header
    header = tk.Frame(screen, bg=theme.BG)
    header.grid(row=0, column=0, columnspan=3, sticky="ew", padx=16, pady=(14, 6))
    ttk.Button(header, text="← Menu", command=showMenu).pack(side="left", padx=(0, 14))
    tk.Label(header, text="FIGHTING GAME", bg=theme.BG, fg=theme.TEXT, font=theme.TITLE_FONT).pack(side="left")
    tk.Label(header, text="v2", bg=theme.BG, fg=theme.GOLD, font=(theme.FONT, 14, "bold")).pack(side="left", padx=(8, 0), pady=(8, 0))
    ttk.Button(header, text="👥 Players", command=onPlayersClick).pack(side="right", padx=(12, 0))
    countsLabel = tk.Label(header, bg=theme.BG, fg=theme.MUTED, font=theme.BODY_FONT)
    countsLabel.pack(side="right")

    # roster
    rosterPanel, rosterBody = theme.panel(screen, "Roster  ·  ranked by power")
    rosterPanel.grid(row=1, column=0, sticky="nsew", padx=(16, 8), pady=8)
    filterRow = tk.Frame(rosterBody, bg=theme.PANEL)
    filterRow.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
    theme.label(filterRow, "Show", fg=theme.MUTED, font=theme.SMALL_FONT).pack(side="left", padx=(0, 8))
    rosterFilter = ttk.Combobox(filterRow, state="readonly", width=10)
    rosterFilter.set(ALL_PLAYERS)
    rosterFilter.pack(side="left", fill="x", expand=True)
    rosterFilter.bind("<<ComboboxSelected>>", onRosterFilterSelected)
    rosterBody.rowconfigure(1, weight=1)
    rosterCanvas = tk.Canvas(rosterBody, width=250, height=390, bg=theme.PANEL, highlightthickness=0, cursor="hand2")
    rosterCanvas.grid(row=1, column=0, sticky="ns")
    rosterScroll = ttk.Scrollbar(rosterBody, orient="vertical", command=rosterCanvas.yview)
    rosterScroll.grid(row=1, column=1, sticky="ns")
    rosterCanvas.config(yscrollcommand=rosterScroll.set)
    rosterCanvas.bind("<Button-1>", onRosterClick)
    rosterCanvas.bind("<Double-Button-1>", onRosterDoubleClick)
    rosterCanvas.bind("<MouseWheel>", onRosterScroll)

    theme.label(rosterBody, "NEW FIGHTER", fg=theme.MUTED, font=theme.HEADING_FONT).grid(row=2, column=0, columnspan=2, sticky="w", pady=(12, 4))
    createRow = tk.Frame(rosterBody, bg=theme.PANEL)
    createRow.grid(row=3, column=0, columnspan=2, sticky="ew")
    createCharacterEntry = theme.entry(createRow, width=16)
    createCharacterEntry.pack(side="left", fill="x", expand=True, ipady=4)
    createCharacterEntry.bind("<Return>", onCreateCharacterClick)
    ttk.Button(createRow, text="Create", style="Accent.TButton", command=onCreateCharacterClick).pack(side="left", padx=(8, 0))
    ownerRow = tk.Frame(rosterBody, bg=theme.PANEL)
    ownerRow.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(8, 0))
    theme.label(ownerRow, "for", fg=theme.MUTED, font=theme.SMALL_FONT).pack(side="left", padx=(0, 8))
    newOwnerChoice = ttk.Combobox(ownerRow, state="readonly", width=10)
    newOwnerChoice.pack(side="left", fill="x", expand=True)

    # fighter card
    cardPanel, cardBody = theme.panel(screen, "Fighter")
    cardPanel.grid(row=1, column=1, sticky="nsew", padx=8, pady=8)

    portraitCanvas = tk.Canvas(cardBody, width=PORTRAIT_WIDTH, height=PORTRAIT_HEIGHT, bg=theme.PANEL, highlightthickness=0)
    portraitCanvas.grid(row=0, column=0, sticky="n")
    drawArena(portraitCanvas, PORTRAIT_WIDTH, PORTRAIT_HEIGHT, PORTRAIT_GROUND)

    infoFrame = tk.Frame(cardBody, bg=theme.PANEL)
    infoFrame.grid(row=0, column=1, sticky="nw", padx=(18, 0))
    nameLabel = theme.label(infoFrame, font=theme.NAME_FONT)
    nameLabel.pack(anchor="w")
    subtitleLabel = theme.label(infoFrame, fg=theme.MUTED, font=theme.SMALL_FONT)
    subtitleLabel.pack(anchor="w", pady=(0, 8))
    ownerRow = tk.Frame(infoFrame, bg=theme.PANEL)
    ownerRow.pack(anchor="w", pady=(0, 10))
    theme.label(ownerRow, "Owner", fg=theme.MUTED, font=theme.SMALL_FONT).pack(side="left", padx=(0, 8))
    ownerChoice = ttk.Combobox(ownerRow, state="readonly", width=14)
    ownerChoice.pack(side="left")
    ownerChoice.bind("<<ComboboxSelected>>", onOwnerSelected)
    levelCanvas = tk.Canvas(infoFrame, width=270, height=28, bg=theme.PANEL, highlightthickness=0)
    levelCanvas.pack(anchor="w", pady=(0, 6))
    statsCanvas = tk.Canvas(infoFrame, width=270, height=160, bg=theme.PANEL, highlightthickness=0)
    statsCanvas.pack(anchor="w")

    theme.label(cardBody, "SPECIAL MOVES", fg=theme.MUTED, font=theme.HEADING_FONT).grid(row=1, column=0, columnspan=2, sticky="w", pady=(14, 6))
    movesInfoLabel = theme.label(cardBody, fg=theme.MUTED, font=theme.SMALL_FONT)
    movesInfoLabel.grid(row=1, column=0, columnspan=2, sticky="e", pady=(14, 6))
    movesText = theme.textBox(cardBody, height=6, width=40)
    movesText.grid(row=2, column=0, columnspan=2, sticky="ew")
    movesText.tag_config("name", foreground=theme.TEXT, font=theme.BOLD_FONT)
    movesText.tag_config("muted", foreground=theme.MUTED)
    movesText.tag_config("link", foreground=theme.BLUE, font=theme.SMALL_FONT)
    movesText.tag_config("deleteLink", foreground=theme.MUTED, font=theme.SMALL_FONT)
    for linkTag in ("link", "deleteLink"):
        movesText.tag_bind(linkTag, "<Enter>", lambda event: movesText.config(cursor="hand2"))
        movesText.tag_bind(linkTag, "<Leave>", lambda event: movesText.config(cursor="arrow"))
    # each move is colored by its first block
    for block in BLOCKS.values():
        movesText.tag_config(block["id"], foreground=block["color"])

    actionRow = tk.Frame(cardBody, bg=theme.PANEL)
    actionRow.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(14, 0))
    customizeButton = ttk.Button(actionRow, text="🎨 Customize Look", style="Gold.TButton", command=onCustomizeClick)
    customizeButton.pack(side="left")
    newMoveButton = ttk.Button(actionRow, text="✨ New Move", style="Accent.TButton", command=onNewMoveClick)
    newMoveButton.pack(side="left", padx=(8, 0))
    deleteButton = ttk.Button(actionRow, text="Delete", style="Small.TButton", command=onDeleteClick)
    deleteButton.pack(side="right")

    trainRow = tk.Frame(cardBody, bg=theme.PANEL)
    trainRow.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(10, 0))
    theme.label(trainRow, "Train", fg=theme.MUTED, font=theme.SMALL_FONT).pack(side="left", padx=(0, 8))
    trainAttribute = ttk.Combobox(trainRow, values=ATTRIBUTE_CHOICES, state="readonly", width=10)
    trainAttribute.set("Random")
    trainAttribute.pack(side="left")
    trainButton = ttk.Button(trainRow, text="Train", style="Accent.TButton", command=lambda: onTrainClick(1))
    trainButton.pack(side="left", padx=(8, 0))
    trainTenButton = ttk.Button(trainRow, text="Train ×10", command=lambda: onTrainClick(10))
    trainTenButton.pack(side="left", padx=(8, 0))

    # right column
    rightColumn = tk.Frame(screen, bg=theme.BG)
    rightColumn.grid(row=1, column=2, sticky="nsew", padx=(8, 16), pady=8)
    rightColumn.rowconfigure(2, weight=1)

    fightPanel, fightBody = theme.panel(rightColumn, "Fight")
    fightPanel.grid(row=0, column=0, sticky="ew")
    matchupCanvas = tk.Canvas(fightBody, width=MATCHUP_WIDTH, height=MATCHUP_HEIGHT, bg=theme.PANEL, highlightthickness=0)
    matchupCanvas.pack()
    drawArena(matchupCanvas, MATCHUP_WIDTH, MATCHUP_HEIGHT, MATCHUP_GROUND)
    chooseRow = tk.Frame(fightBody, bg=theme.PANEL)
    chooseRow.pack(fill="x", pady=(10, 0))
    fighter1Choice = ttk.Combobox(chooseRow, state="readonly", width=12)
    fighter1Choice.pack(side="left")
    theme.label(chooseRow, "vs", fg=theme.MUTED).pack(side="left", expand=True)
    fighter2Choice = ttk.Combobox(chooseRow, state="readonly", width=12)
    fighter2Choice.pack(side="right")
    for dropdown in (fighter1Choice, fighter2Choice):
        dropdown.bind("<<ComboboxSelected>>", lambda event: drawMatchup())
    fightButtons = tk.Frame(fightBody, bg=theme.PANEL)
    fightButtons.pack(fill="x", pady=(10, 0))
    ttk.Button(fightButtons, text="🎲 Random", command=onRandomMatchupClick).pack(side="left")
    ttk.Button(fightButtons, text="FIGHT!", style="Fight.TButton", command=onFightButtonClick).pack(side="right")

    trainEveryonePanel, trainEveryoneBody = theme.panel(rightColumn, "Train Everyone")
    trainEveryonePanel.grid(row=1, column=0, sticky="ew", pady=16)
    trainEveryoneTimes = ttk.Spinbox(trainEveryoneBody, from_=1, to=100, width=4)
    trainEveryoneTimes.set(5)
    trainEveryoneTimes.pack(side="left")
    theme.label(trainEveryoneBody, "times in", fg=theme.MUTED, font=theme.SMALL_FONT).pack(side="left", padx=8)
    trainEveryoneAttribute = ttk.Combobox(trainEveryoneBody, values=ATTRIBUTE_CHOICES, state="readonly", width=9)
    trainEveryoneAttribute.set("Random")
    trainEveryoneAttribute.pack(side="left")
    ttk.Button(trainEveryoneBody, text="Go", style="Accent.TButton", command=onTrainEveryoneClick).pack(side="right")

    historyPanel, historyBody = theme.panel(rightColumn, "Fight History")
    historyPanel.grid(row=2, column=0, sticky="nsew")
    historyText = theme.textBox(historyBody, height=6, width=36)
    historyText.pack(fill="both", expand=True)
    historyText.config(font=theme.SMALL_FONT)
    historyText.tag_config("newest", foreground=theme.GOLD)
    historyText.tag_config("muted", foreground=theme.MUTED)

    # status bar
    statusBar = tk.Frame(screen, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
    statusBar.grid(row=2, column=0, columnspan=3, sticky="ew", padx=16, pady=(8, 16))
    statusLabel = tk.Label(statusBar, text="Welcome! Create fighters, customize them, train them, and make them fight.",
                           bg=theme.PANEL, fg=theme.MUTED, font=theme.SMALL_FONT, anchor="w")
    statusLabel.pack(fill="x", padx=12, pady=8)

    screen.rowconfigure(1, weight=1)

    # keep the fighter you were looking at last time, if they're still around
    if selectedName not in characters:
        names = rankedNames()
        selectedName = names[0] if names else None
    refreshAll()
    animatePortrait()
    screen.bind("<Destroy>", lambda event: root.after_cancel(portraitAnimation))
    return screen


# Builds the main window, loads the save, shows the main menu and runs until the window is closed
def run():
    global root
    root = tk.Tk()
    root.title("Fighting Game")
    theme.setupStyles(root)
    root.rowconfigure(0, weight=1)
    root.columnconfigure(0, weight=1)

    load()
    # the Characters screen is the biggest, so size the window to fit it. Then it doesn't jump around when switching screens
    root.withdraw()
    showScreen(buildCharactersScreen)
    root.update_idletasks()
    root.minsize(currentScreen.winfo_reqwidth(), currentScreen.winfo_reqheight())
    showMenu()
    root.deiconify()

    root.mainloop()
