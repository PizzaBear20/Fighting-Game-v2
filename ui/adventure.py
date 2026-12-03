import random
import tkinter as tk
from tkinter import ttk, messagebox

from core.adventure import Adventure, ACTION_POINTS, CHALLENGE_COST, MAX_TEAM_SIZE, NPC_FIGHT_COST, REFUSE_XP, \
    SPOT_TRAINING_SESSIONS, TILES, listAreas, loadArea, maxHP
from core.character import STAT_NAMES
from core.battle import maxMana
from core.enemies import loadEnemies
from ui import theme
from ui.battle import BattleWindow, DuelWindow
from ui.drawing import darker, lighter, drawFighter


# Adventure mode: a hot-seat map. With no adventure going on it shows the setup (pick an area and
# up to MAX_TEAM_SIZE fighters per player). Otherwise it shows the map, the teams and a log.
# Enemy NPCs stand on the map; fighting one opens a BattleWindow (ui/battle.py) on top, and a duel
# between two players' fighters opens a DuelWindow.
# The rules are all in core/adventure.py; this screen only draws them and passes clicks along
class AdventureScreen:
    TILE = 48               # size of a map tile in pixels
    TEAM_WIDTH = 300        # width of the team list on the right
    TEAM_ROW = 44           # height of one fighter in the team list
    TEAM_HEADER = 26        # height of a player's name in the team list
    BANNER_TIME = 1400      # how long "Bob's turn!" stays on the map, in milliseconds

    # each player in the adventure gets a color, in turn order
    PLAYER_COLORS = [theme.BLUE, theme.RED, theme.GREEN, theme.GOLD, "#b47cff", "#ff9f43"]

    TILE_COLORS = {
        "grass": "#3f7a3a",
        "forest": "#2c5e30",
        "mountain": "#6b665f",
        "water": "#2a5d94",
        "town": "#3f7a3a",
    }
    MOVE_COLOR = "#7dff8a"
    RIVAL_COLOR = theme.RED
    NPC_COLOR = "#ff9f43"        # NPCs the selected fighter still has to beat
    BEATEN_COLOR = "#9aa0b4"     # NPCs they've already beaten
    SELECT_COLOR = theme.GOLD
    HP_COLOR = theme.GREEN
    LOW_HP_COLOR = theme.RED

    # adventure is the Adventure going on, or None. onChange(adventure) is called after every
    # change (with None when the adventure ends) and saves the game. onFight(historyLine) adds a
    # finished duel to the fight history (onChange saves it straight after)
    def __init__(self, parent, onBack, characters, players, adventure, onChange, onFight=None):
        self.onBack = onBack
        self.characters = characters
        self.players = players
        self.adventure = adventure
        self.onChange = onChange
        self.onFight = onFight
        self.selected = None      # name of the fighter that was clicked
        self.bannerId = None      # after() id for hiding the turn banner

        self.frame = tk.Frame(parent, bg=theme.BG)
        self.frame.rowconfigure(0, weight=1)
        self.frame.columnconfigure(0, weight=1)
        self.frame.bind("<Destroy>", self.onDestroy)
        self.content = None
        self.show()

    def onDestroy(self, event):
        if event.widget is self.frame and self.bannerId:
            self.frame.after_cancel(self.bannerId)
            self.bannerId = None

    # Builds the setup or the map, whichever fits
    def show(self):
        if self.content is not None:
            self.content.destroy()
        self.content = tk.Frame(self.frame, bg=theme.BG)
        self.content.grid(row=0, column=0, sticky="nsew")
        if self.adventure is None:
            self.buildSetup()
        else:
            self.buildMap()

    # ---------- setup ----------

    def buildSetup(self):
        self.content.rowconfigure(0, weight=1)
        self.content.columnconfigure(0, weight=1)
        box, body = theme.panel(self.content)
        box.grid(row=0, column=0, padx=16, pady=16)
        theme.label(body, "ADVENTURE", font=theme.TITLE_FONT).pack(padx=40, pady=(16, 4))
        theme.label(body, "Take turns on one computer. Walk the map and beat the enemies waiting around it, "
                          "train at the training spots, rest in towns, and challenge each other's fighters to duels.",
                    fg=theme.MUTED, wraplength=520, justify="center").pack(padx=30)

        # the areas that load. Broken area files are listed so they can be fixed
        self.areas = []
        broken = []
        for areaId in listAreas():
            try:
                self.areas.append(loadArea(areaId))
            except ValueError as error:
                broken.append(str(error))

        areaRow = tk.Frame(body, bg=theme.PANEL)
        areaRow.pack(pady=(18, 4))
        theme.label(areaRow, "Area", font=theme.BOLD_FONT).pack(side="left", padx=(0, 8))
        self.areaChoice = ttk.Combobox(areaRow, state="readonly", width=22, values=[area["name"] for area in self.areas])
        self.areaChoice.pack(side="left")
        self.areaChoice.bind("<<ComboboxSelected>>", lambda event: self.showAreaDescription())
        self.areaDescription = theme.label(body, "", fg=theme.MUTED, font=theme.SMALL_FONT, wraplength=520, justify="center")
        self.areaDescription.pack(padx=30)
        if self.areas:
            self.areaChoice.current(0)
            self.showAreaDescription()
        # without a working enemies file there are no NPCs to fight, so say why
        try:
            loadEnemies()
        except ValueError as error:
            broken.append(f"{error}, so there won't be any enemies on the map")
        for problem in broken:
            theme.label(body, "⚠ " + problem, fg=theme.RED, font=theme.SMALL_FONT).pack()

        theme.label(body, f"Each player picks up to {MAX_TEAM_SIZE} fighters", font=theme.BOLD_FONT).pack(pady=(18, 6))
        teamsRow = tk.Frame(body, bg=theme.PANEL)
        teamsRow.pack(padx=20)
        # player -> [(fighter name, BooleanVar, Checkbutton)]
        self.picks = {}
        for player in self.players:
            column = tk.Frame(teamsRow, bg=theme.PANEL_LIGHT, padx=12, pady=10)
            column.pack(side="left", anchor="n", padx=6)
            theme.label(column, player, font=theme.BOLD_FONT).pack(anchor="w")
            fighters = sorted((character for character in self.characters.values() if character.owner == player),
                              key=lambda character: -character.powerLevel())
            if not fighters:
                theme.label(column, "No fighters yet", fg=theme.MUTED, font=theme.SMALL_FONT).pack(anchor="w")
            self.picks[player] = []
            for character in fighters:
                picked = tk.BooleanVar(value=False)
                check = tk.Checkbutton(column, text=f"{character.name}  (Lv {character.level})", variable=picked,
                                       command=lambda player=player: self.limitPicks(player),
                                       bg=theme.PANEL_LIGHT, fg=theme.TEXT, selectcolor=theme.PANEL,
                                       activebackground=theme.PANEL_LIGHT, activeforeground=theme.TEXT,
                                       disabledforeground=theme.MUTED, font=theme.BODY_FONT, anchor="w",
                                       highlightthickness=0, bd=0)
                check.pack(anchor="w", pady=1)
                self.picks[player].append((character.name, picked, check))
        if not self.players:
            theme.label(teamsRow, "Add players and give them fighters on the Characters screen first.",
                        fg=theme.MUTED).pack()

        self.setupStatus = theme.label(body, "", fg=theme.RED)
        self.setupStatus.pack(pady=(12, 0))
        buttons = tk.Frame(body, bg=theme.PANEL)
        buttons.pack(pady=(8, 16))
        ttk.Button(buttons, text="← Back to Menu", command=self.onBack).pack(side="left", padx=6)
        startButton = ttk.Button(buttons, text="Start Adventure", style="Accent.TButton", command=self.onStartClick)
        startButton.pack(side="left", padx=6)
        if not self.areas:
            startButton.state(["disabled"])
            self.setupStatus.config(text="There are no area files in data/areas.")

    def showAreaDescription(self):
        area = self.areas[self.areaChoice.current()]
        self.areaDescription.config(text=f"{area['description']}  ({area['width']}×{area['height']} tiles)")

    # Once a player has picked MAX_TEAM_SIZE fighters, their other fighters can't be picked
    def limitPicks(self, player):
        picks = self.picks[player]
        full = sum(picked.get() for name, picked, check in picks) >= MAX_TEAM_SIZE
        for name, picked, check in picks:
            check.config(state=tk.DISABLED if full and not picked.get() else tk.NORMAL)

    def onStartClick(self):
        teams = {player: [name for name, picked, check in picks if picked.get()] for player, picks in self.picks.items()}
        try:
            adventure = Adventure.start(self.areas[self.areaChoice.current()], teams, self.characters)
        except ValueError as error:
            self.setupStatus.config(text=str(error))
            return
        self.adventure = adventure
        self.onChange(adventure)
        self.show()
        self.showTurnBanner()

    # ---------- the map ----------

    def buildMap(self):
        area = self.adventure.area
        self.content.columnconfigure(0, weight=1)
        self.content.rowconfigure(2, weight=1)

        # top bar: day and area, whose turn it is, buttons
        top = tk.Frame(self.content, bg=theme.BG)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(14, 6))
        self.dayLabel = tk.Label(top, bg=theme.BG, fg=theme.TEXT, font=theme.NAME_FONT)
        self.dayLabel.pack(side="left")
        self.turnLabel = tk.Label(top, bg=theme.BG, font=(theme.FONT, 18, "bold"))
        self.turnLabel.pack(side="left", padx=(20, 0))
        ttk.Button(top, text="Quit Adventure", command=self.onQuitClick).pack(side="right")
        ttk.Button(top, text="← Menu", command=self.onBack).pack(side="right", padx=8)
        self.endTurnButton = ttk.Button(top, text="End Turn ▶", style="Gold.TButton", command=self.onEndTurnClick)
        self.endTurnButton.pack(side="right", padx=8)

        # the map on the left
        mapBox = tk.Frame(self.content, bg=theme.BG)
        mapBox.grid(row=1, column=0, sticky="n", padx=(16, 8))
        self.mapWidth = area["width"] * self.TILE
        self.mapHeight = area["height"] * self.TILE
        self.mapCanvas = tk.Canvas(mapBox, width=self.mapWidth, height=self.mapHeight, bg=theme.BG,
                                   highlightthickness=1, highlightbackground=theme.BORDER, cursor="hand2")
        self.mapCanvas.pack()
        self.mapCanvas.bind("<Button-1>", self.onMapClick)
        self.mapCanvas.bind("<Motion>", self.onMapHover)
        self.mapCanvas.bind("<Leave>", lambda event: self.tileInfo.config(text=""))
        self.tileInfo = theme.label(mapBox, "", fg=theme.MUTED, font=theme.SMALL_FONT, anchor="w")
        self.tileInfo.pack(fill="x", pady=(4, 0))
        self.drawTiles()

        # the teams and the selected fighter on the right
        side = tk.Frame(self.content, bg=theme.BG)
        side.grid(row=1, column=1, rowspan=2, sticky="nsew", padx=(8, 16))
        side.rowconfigure(0, weight=1)
        teamBox, teamBody = theme.panel(side, "Teams")
        teamBox.grid(row=0, column=0, sticky="nsew")
        self.teamCanvas = tk.Canvas(teamBody, width=self.TEAM_WIDTH, height=200, bg=theme.PANEL, highlightthickness=0)
        self.teamCanvas.pack(fill="both", expand=True)
        self.teamCanvas.bind("<Button-1>", self.onTeamClick)

        fighterBox, fighterBody = theme.panel(side, "Selected fighter")
        fighterBox.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        self.fighterName = theme.label(fighterBody, "", font=theme.BOLD_FONT, anchor="w")
        self.fighterName.pack(fill="x")
        self.fighterInfo = theme.label(fighterBody, "", fg=theme.MUTED, font=theme.SMALL_FONT, anchor="w",
                                       justify="left", wraplength=self.TEAM_WIDTH)
        self.fighterInfo.pack(fill="x", pady=(2, 8))
        self.actionRow = tk.Frame(fighterBody, bg=theme.PANEL)
        self.actionRow.pack(fill="x")
        self.challengeRow = tk.Frame(fighterBody, bg=theme.PANEL)
        self.challengeRow.pack(fill="x")
        self.hint = theme.label(fighterBody, "", fg=theme.MUTED, font=theme.SMALL_FONT, anchor="w", justify="left",
                                wraplength=self.TEAM_WIDTH)
        self.hint.pack(fill="x", pady=(8, 0))

        # the log along the bottom
        logBox, logBody = theme.panel(self.content, "What happened")
        logBox.grid(row=2, column=0, sticky="nsew", padx=(16, 8), pady=(8, 16))
        self.logText = theme.textBox(logBody, height=6, width=40)
        self.logText.config(font=theme.SMALL_FONT)
        self.logText.tag_config("day", foreground=theme.GOLD)
        self.logText.tag_config("levelUp", foreground=theme.GOLD)
        self.logText.pack(fill="both", expand=True)

        self.selectFirstFighter()
        self.redraw()

    # Picks the current player's first fighter, so there's always someone to act with
    def selectFirstFighter(self):
        team = self.adventure.team(self.adventure.currentPlayer())
        self.selected = team[0]["name"] if team else None

    def playerColor(self, player):
        index = self.adventure.turnOrder.index(player) if player in self.adventure.turnOrder else 0
        return self.PLAYER_COLORS[index % len(self.PLAYER_COLORS)]

    # Redraws everything that changes when someone acts
    def redraw(self):
        adventure = self.adventure
        if self.selected is not None and adventure.member(self.selected) is None:
            self.selectFirstFighter()
        player = adventure.currentPlayer()
        self.dayLabel.config(text=f"Day {adventure.day}  ·  {adventure.area['name']}")
        self.turnLabel.config(text=f"▶ {player}'s turn", fg=self.playerColor(player))
        self.drawMarks()
        self.drawNPCs()
        self.drawFighters()
        self.drawTeams()
        self.updateFighterPanel()
        self.updateLog()

    # ---------- drawing the map ----------

    def tileBox(self, x, y):
        return x * self.TILE, y * self.TILE, (x + 1) * self.TILE, (y + 1) * self.TILE

    # The ground never changes, so it's drawn once
    def drawTiles(self):
        canvas = self.mapCanvas
        area = self.adventure.area
        for y in range(area["height"]):
            for x in range(area["width"]):
                tileType = area["tiles"][y][x]
                left, top, right, bottom = self.tileBox(x, y)
                color = self.TILE_COLORS.get(tileType, "#555555")
                canvas.create_rectangle(left, top, right, bottom, fill=color, outline=darker(color, 0.15), tags="tiles")
                # each tile gets its own little random details, the same every time it's drawn
                self.drawTileDetails(canvas, tileType, left, top, random.Random(x * 1000 + y), color)
        startX, startY = area["start"]
        left, top, right, bottom = self.tileBox(startX, startY)
        canvas.create_text(right - 4, top + 3, text="⚑", fill=theme.TEXT, anchor="ne", font=theme.SMALL_FONT, tags="tiles")
        for spot in area["spots"]:
            self.drawSpot(canvas, spot)

    # A training spot: a dotted outline in its stat's color and a little picture of what it is
    def drawSpot(self, canvas, spot):
        left, top, right, bottom = self.tileBox(spot["x"], spot["y"])
        color = theme.STAT_COLORS.get(spot["stat"], theme.TEXT)
        canvas.create_rectangle(left + 4, top + 4, right - 4, bottom - 4, outline=color, width=2, dash=(2, 2),
                                tags="tiles")
        cx, cy = left + self.TILE / 2, top + 20
        stat = spot["stat"]
        if stat == "strength":
            for x0, y0, size in ((cx - 15, cy - 2, 15), (cx - 3, cy - 7, 17)):
                canvas.create_oval(x0, y0, x0 + size, y0 + size * 0.85, fill="#888d96", outline="#55585f", tags="tiles")
        elif stat == "speed":
            canvas.create_oval(cx - 17, cy - 8, cx + 17, cy + 10, outline="#c9a16c", width=4, tags="tiles")
            canvas.create_oval(cx - 17, cy - 8, cx + 17, cy + 10, outline="#f5f6fa", width=1, dash=(3, 3), tags="tiles")
        elif stat == "health":
            canvas.create_oval(cx - 15, cy - 7, cx + 15, cy + 9, fill="#4eadd0", outline="#9fe0f5", width=2, tags="tiles")
            canvas.create_line(cx - 5, cy + 1, cx + 5, cy + 1, fill="#ffffff", width=3, tags="tiles")
            canvas.create_line(cx, cy - 4, cx, cy + 6, fill="#ffffff", width=3, tags="tiles")
        elif stat == "defense":
            for px in (cx - 10, cx + 10):
                canvas.create_rectangle(px - 3, cy - 10, px + 3, cy + 12, fill="#8b5a2b", outline="#4a2f15", tags="tiles")
                canvas.create_line(px - 8, cy - 3, px + 8, cy - 3, fill="#8b5a2b", width=3, tags="tiles")
                canvas.create_rectangle(px - 4, cy + 2, px + 4, cy + 6, fill="#d7b17b", outline="", tags="tiles")
        elif stat == "mana":
            canvas.create_rectangle(cx - 9, cy + 8, cx + 9, cy + 13, fill="#888d96", outline="#55585f", tags="tiles")
            canvas.create_polygon(cx, cy - 13, cx + 8, cy - 1, cx, cy + 9, cx - 8, cy - 1, fill=color,
                                  outline="#e3ccff", tags="tiles")
        elif stat == "battleIQ":
            for sx, sy in ((cx - 13, cy - 2), (cx, cy - 8), (cx + 13, cy - 2)):
                canvas.create_rectangle(sx - 5, sy - 5, sx + 5, sy + 5, fill="#888d96", outline="#55585f", tags="tiles")
            canvas.create_text(cx, cy - 8, text="?", fill=color, font=(theme.FONT, 10, "bold"), tags="tiles")

    def drawTileDetails(self, canvas, tileType, left, top, rng, color):
        t = self.TILE
        if tileType in ("grass", "town"):
            for count in range(rng.randint(2, 4)):
                gx, gy = left + rng.uniform(5, t - 5), top + rng.uniform(8, t - 4)
                canvas.create_line(gx - 3, gy - 4, gx, gy, gx + 3, gy - 4, fill=lighter(color, 0.2), tags="tiles")
        if tileType == "forest":
            for count in range(3):
                tx, ty = left + rng.uniform(10, t - 10), top + rng.uniform(18, t - 4)
                canvas.create_line(tx, ty, tx, ty - 6, fill="#5b3a1e", width=3, tags="tiles")
                canvas.create_polygon(tx - 9, ty - 5, tx, ty - 22, tx + 9, ty - 5, fill=darker(color, 0.25),
                                      outline=lighter(color, 0.1), tags="tiles")
        elif tileType == "mountain":
            peak = left + rng.uniform(18, t - 18)
            canvas.create_polygon(left + 3, top + t - 4, peak, top + 6, left + t - 3, top + t - 4,
                                  fill=lighter(color, 0.15), outline=darker(color, 0.3), tags="tiles")
            canvas.create_polygon(peak - 7, top + 15, peak, top + 6, peak + 7, top + 15, peak, top + 12,
                                  fill="#f5f6fa", outline="", tags="tiles")
        elif tileType == "water":
            for waveY in (top + 16, top + 32):
                waveX = left + rng.uniform(4, 14)
                canvas.create_line(waveX, waveY, waveX + 6, waveY - 3, waveX + 12, waveY, waveX + 18, waveY - 3,
                                   fill=lighter(color, 0.3), smooth=True, width=2, tags="tiles")
        elif tileType == "town":
            for hx, hy, size in ((left + 13, top + 30, 10), (left + 32, top + 22, 9)):
                canvas.create_rectangle(hx - size, hy - size * 0.6, hx + size, hy + size, fill="#e0c89a",
                                        outline="#7a5c3a", tags="tiles")
                canvas.create_polygon(hx - size - 3, hy - size * 0.6, hx, hy - size * 1.6, hx + size + 3, hy - size * 0.6,
                                      fill="#c0392b", outline="#7a1f16", tags="tiles")

    # Outlines where the selected fighter can go
    def drawMarks(self):
        canvas = self.mapCanvas
        canvas.delete("marks")
        member = self.adventure.member(self.selected) if self.selected else None
        if member is None:
            return
        for (x, y), cost in self.adventure.moveChoices(self.selected).items():
            left, top, right, bottom = self.tileBox(x, y)
            canvas.create_rectangle(left + 2, top + 2, right - 2, bottom - 2, outline=self.MOVE_COLOR, width=2,
                                    dash=(4, 2), tags="marks")
            canvas.create_text(left + 5, top + 3, text=str(cost), anchor="nw", fill=self.MOVE_COLOR,
                               font=(theme.FONT, 10, "bold"), tags="marks")
        # other players' fighters close enough to challenge
        if member["player"] == self.adventure.currentPlayer():
            for target in self.adventure.challengeTargets(self.selected):
                rival = self.adventure.member(target)
                left, top, right, bottom = self.tileBox(rival["x"], rival["y"])
                canvas.create_rectangle(left + 5, top + 5, right - 5, bottom - 5, outline=self.RIVAL_COLOR, width=2,
                                        tags="marks")
                canvas.create_text(right - 5, bottom - 4, text="⚔", anchor="se", fill=self.RIVAL_COLOR,
                                   font=(theme.FONT, 11, "bold"), tags="marks")
            # NPCs close enough to fight
            for npc in self.adventure.npcsInReach(self.selected):
                left, top, right, bottom = self.tileBox(npc["x"], npc["y"])
                canvas.create_rectangle(left + 3, top + 3, right - 3, bottom - 3, outline=self.NPC_COLOR, width=2,
                                        tags="marks")
                canvas.create_text(right - 5, bottom - 4, text="⚔", anchor="se", fill=self.NPC_COLOR,
                                   font=(theme.FONT, 11, "bold"), tags="marks")
        left, top, right, bottom = self.tileBox(member["x"], member["y"])
        canvas.create_rectangle(left + 1, top + 1, right - 1, bottom - 1, outline=self.SELECT_COLOR, width=3, tags="marks")

    # NPCs standing on their tiles, with their level. The ring is orange if the selected fighter
    # still has to beat them, and grey with a tick if they already have
    def drawNPCs(self):
        canvas = self.mapCanvas
        canvas.delete("npcs")
        adventure = self.adventure
        for npc in sorted(adventure.npcs(), key=lambda npc: (npc["y"], npc["x"])):
            left, top, right, bottom = self.tileBox(npc["x"], npc["y"])
            beaten = self.selected is not None and adventure.hasBeaten(self.selected, npc)
            color = self.BEATEN_COLOR if beaten else self.NPC_COLOR
            fx, ground = left + self.TILE / 2, bottom - 5
            canvas.create_oval(fx - 13, ground - 4, fx + 13, ground + 3, fill=darker(color, 0.4), outline=color,
                               tags="npcs")
            drawFighter(canvas, fx, ground, adventure.npcEnemy(npc)["look"], -1, scale=0.3, tag="npcs", shadow="")
            canvas.create_text(left + 4, top + 3, text=f"Lv{adventure.npcLevel(npc)}", anchor="nw", fill=color,
                               font=(theme.FONT, 9, "bold"), tags="npcs")
            if beaten:
                canvas.create_text(right - 4, top + 3, text="✓", anchor="ne", fill=theme.GREEN,
                                   font=(theme.FONT, 11, "bold"), tags="npcs")

    # Fighters standing on their tiles. Up to 3 fit on a tile; past that the rest show as "+2"
    def drawFighters(self):
        canvas = self.mapCanvas
        canvas.delete("fighters")
        adventure = self.adventure
        current = adventure.currentPlayer()
        tiles = {}
        for member in adventure.members:
            tiles.setdefault((member["x"], member["y"]), []).append(member)
        # draw from the top row down so fighters lower on the map stand in front
        for (x, y) in sorted(tiles, key=lambda spot: (spot[1], spot[0])):
            # the selected fighter and the current player's team go first, so they're the ones shown
            members = sorted(tiles[(x, y)], key=lambda member: (member["name"] != self.selected, member["player"] != current))
            shown = members[:3]
            left, top, right, bottom = self.tileBox(x, y)
            scale = {1: 0.3, 2: 0.24, 3: 0.2}[len(shown)]
            for index, member in enumerate(shown):
                character = self.characters.get(member["name"])
                if character is None:
                    continue
                fx = left + self.TILE * (index + 0.5) / len(shown)
                ground = bottom - 5
                ringColor = self.playerColor(member["player"])
                ringWidth = 13 * scale / 0.3
                canvas.create_oval(fx - ringWidth, ground - 4, fx + ringWidth, ground + 3, fill=darker(ringColor, 0.2),
                                   outline=ringColor, tags="fighters")
                drawFighter(canvas, fx, ground, character.look, 1 if index % 2 == 0 else -1, scale=scale,
                            tag="fighters", shadow="")
            if len(members) > 3:
                canvas.create_text(right - 3, top + 3, text=f"+{len(members) - 3}", anchor="ne", fill=theme.TEXT,
                                   font=(theme.FONT, 10, "bold"), tags="fighters")
        canvas.tag_raise("marks")

    # A big "Bob's turn!" across the map, so the next player knows it's them
    def showTurnBanner(self):
        canvas = self.mapCanvas
        canvas.delete("banner")
        player = self.adventure.currentPlayer()
        middleX, middleY = self.mapWidth / 2, self.mapHeight / 2
        canvas.create_rectangle(0, middleY - 34, self.mapWidth, middleY + 34, fill=theme.PANEL, outline=self.playerColor(player),
                                width=2, tags="banner")
        canvas.create_text(middleX, middleY, text=f"Day {self.adventure.day} · {player}'s turn!",
                           fill=self.playerColor(player), font=(theme.FONT, 26, "bold"), tags="banner")
        if self.bannerId:
            self.frame.after_cancel(self.bannerId)
        self.bannerId = self.frame.after(self.BANNER_TIME, self.hideTurnBanner)

    def hideTurnBanner(self):
        self.bannerId = None
        self.mapCanvas.delete("banner")

    # ---------- the side panel ----------

    # Every player's fighters with HP and action points. Click a row to select that fighter
    def drawTeams(self):
        canvas = self.teamCanvas
        canvas.delete("all")
        adventure = self.adventure
        self.teamRows = []   # (top, bottom, fighter name) for clicks
        y = 0
        width = self.TEAM_WIDTH
        for player in adventure.turnOrder:
            color = self.playerColor(player)
            isCurrent = player == adventure.currentPlayer()
            canvas.create_text(2, y + 12, text=("▶ " if isCurrent else "") + player, anchor="w", fill=color,
                               font=theme.BOLD_FONT)
            y += self.TEAM_HEADER
            for member in adventure.team(player):
                character = self.characters.get(member["name"])
                if character is None:
                    continue
                top, bottom = y, y + self.TEAM_ROW - 4
                if member["name"] == self.selected:
                    canvas.create_rectangle(0, top, width, bottom, fill=theme.PANEL_LIGHT, outline=self.SELECT_COLOR)
                else:
                    canvas.create_rectangle(0, top, width, bottom, fill=theme.PANEL_LIGHT, outline="")
                canvas.create_text(10, top + 11, text=f"{character.name}", anchor="w", fill=theme.TEXT, font=theme.BOLD_FONT)
                canvas.create_text(width - 10, top + 11, text=f"Lv {character.level}", anchor="e", fill=theme.MUTED,
                                   font=theme.SMALL_FONT)
                # HP bar
                hp, fullHP = adventure.hp(member["name"], self.characters), maxHP(character)
                barLeft, barRight, barTop = 10, width - 90, top + 25
                canvas.create_rectangle(barLeft, barTop, barRight, barTop + 9, fill=theme.BG, outline="")
                fill = barLeft + (barRight - barLeft) * hp / max(1, fullHP)
                barColor = self.HP_COLOR if hp > fullHP * 0.3 else self.LOW_HP_COLOR
                if hp > 0:
                    canvas.create_rectangle(barLeft, barTop, fill, barTop + 9, fill=barColor, outline="")
                canvas.create_text(barRight + 6, barTop + 4, text=f"{hp}/{fullHP}", anchor="w", fill=theme.MUTED,
                                   font=(theme.FONT, 9))
                # action point dots, only on the current player's turn
                if isCurrent:
                    for point in range(ACTION_POINTS):
                        dotX = width - 12 - (ACTION_POINTS - 1 - point) * 11
                        dotColor = theme.GOLD if point < member["ap"] else theme.BORDER
                        canvas.create_oval(dotX - 4, barTop, dotX + 4, barTop + 8, fill=dotColor, outline="")
                self.teamRows.append((top, bottom, member["name"]))
                y += self.TEAM_ROW
            y += 6
        canvas.config(height=max(200, y))

    def updateFighterPanel(self):
        for widget in self.actionRow.winfo_children():
            widget.destroy()
        for widget in self.challengeRow.winfo_children():
            widget.destroy()
        adventure = self.adventure
        member = adventure.member(self.selected) if self.selected else None
        if member is None:
            self.fighterName.config(text="Nobody selected")
            self.fighterInfo.config(text="")
            self.hint.config(text="Click a fighter on the map or in the list.")
            return
        character = self.characters[member["name"]]
        name = member["name"]
        self.fighterName.config(text=f"{character.name}  ·  {member['player']}", fg=self.playerColor(member["player"]))
        self.fighterInfo.config(text=f"Lv {character.level}  ·  HP {adventure.hp(name, self.characters)}/{maxHP(character)}"
                                     f"  ·  MP {adventure.mp(name, self.characters)}/{maxMana(character.mana)}"
                                     f"  ·  {member['ap']}/{ACTION_POINTS} AP\n"
                                     f"Enemies beaten: {adventure.beatenCount(name)}/{len(adventure.npcs())}\n"
                                     f"On: {self.placeText(member['x'], member['y'])}")
        problems = []
        for action in adventure.availableActions(member["name"], self.characters):
            button = ttk.Button(self.actionRow, text=f"{action['name']} ({action['cost']} AP)", style="Accent.TButton",
                                command=lambda kind=action["kind"]: self.onActionClick(kind))
            button.pack(side="left", padx=(0, 6))
            if action["problem"]:
                button.state(["disabled"])
                problems.append(action["problem"])
        # a Fight button for each NPC and a Challenge button for each rival close enough, on this
        # player's turn
        if member["player"] == adventure.currentPlayer():
            for npc in adventure.npcsInReach(name):
                label = "Rematch" if adventure.hasBeaten(name, npc) else "⚔ Fight"
                button = ttk.Button(self.challengeRow, style="Fight.TButton",
                                    text=f"{label} {adventure.npcName(npc)} (Lv {adventure.npcLevel(npc)}, "
                                         f"{NPC_FIGHT_COST} AP)",
                                    command=lambda npcId=npc["id"]: self.onFightClick(npcId))
                button.pack(anchor="w", pady=(6, 0))
                problem = adventure.npcProblem(name, npc["id"])
                if problem:
                    button.state(["disabled"])
                    problems.append(problem)
            for target in adventure.challengeTargets(name):
                button = ttk.Button(self.challengeRow, text=f"⚔ Challenge {target} ({CHALLENGE_COST} AP)",
                                    style="Fight.TButton", command=lambda target=target: self.onChallengeClick(target))
                button.pack(anchor="w", pady=(6, 0))
                problem = adventure.challengeProblem(name, target)
                if problem:
                    button.state(["disabled"])
                    problems.append(problem)

        turnProblem = adventure.turnProblem(member["name"])
        if member["player"] != adventure.currentPlayer():
            hint = turnProblem
        elif all(teamMember["ap"] <= 0 for teamMember in adventure.team(member["player"])):
            hint = "Everyone is out of action points. Click End Turn."
        elif turnProblem:
            hint = turnProblem + ". Pick another fighter or End Turn."
        else:
            hint = "Click a green tile to move there."
            if adventure.npcsInReach(name):
                hint += " An enemy is in reach: fight it!"
            if adventure.challengeTargets(name):
                hint += " A rival is in reach: challenge them!"
            # the turn problems are already in the hint, so only list the action's own problems
            extra = sorted(set(problems))
            if extra:
                hint += "\n" + "\n".join(extra)
        self.hint.config(text=hint)

    def updateLog(self):
        lines = []
        for text in self.adventure.log[-60:]:
            if text.startswith("Day "):
                tag = "day"
            elif "Level up!" in text:
                tag = "levelUp"
            else:
                tag = ""
            lines.append((text + "\n", tag))
        theme.setText(self.logText, lines)
        self.logText.see(tk.END)

    # ---------- clicks ----------

    def tileUnderMouse(self, event):
        x, y = int(event.x // self.TILE), int(event.y // self.TILE)
        area = self.adventure.area
        if 0 <= x < area["width"] and 0 <= y < area["height"]:
            return x, y
        return None

    # Click a green tile to move the selected fighter there, or a fighter to select them.
    # Clicking a tile with several fighters again picks the next one
    def onMapClick(self, event):
        spot = self.tileUnderMouse(event)
        if spot is None:
            return
        self.hideTurnBanner()
        adventure = self.adventure
        if self.selected and spot in adventure.moveChoices(self.selected):
            self.handleEvent(adventure.move(self.selected, *spot, self.characters))
            return
        # clicking an NPC in reach fights it; otherwise it says who it is and why not
        npc = adventure.npcAt(*spot)
        if npc is not None:
            problem = adventure.npcProblem(self.selected, npc["id"]) if self.selected else None
            if self.selected and problem is None:
                self.onFightClick(npc["id"])
            else:
                self.hint.config(text=self.npcText(npc) + (f"\n{problem}." if problem else ""))
            return
        here = adventure.membersAt(*spot)
        if here:
            current = adventure.currentPlayer()
            here.sort(key=lambda member: member["player"] != current)
            names = [member["name"] for member in here]
            if self.selected in names:
                self.selected = names[(names.index(self.selected) + 1) % len(names)]
            else:
                self.selected = names[0]
            self.redraw()
        elif self.selected:
            problem = adventure.moveProblem(self.selected, *spot)
            if problem:
                self.hint.config(text=problem)

    def onMapHover(self, event):
        spot = self.tileUnderMouse(event)
        if spot is None:
            self.tileInfo.config(text="")
            return
        text = self.placeText(*spot)
        here = [member["name"] for member in self.adventure.membersAt(*spot)]
        if here:
            text += "   Here: " + ", ".join(here)
        npc = self.adventure.npcAt(*spot)
        if npc is not None:
            text += "   " + self.npcText(npc)
        self.tileInfo.config(text=text)

    # "Grass — Open fields.", or what a training spot there trains
    def placeText(self, x, y):
        spot = self.adventure.spotAt(x, y)
        if spot is not None:
            return f"{spot['name']} — Train here for {SPOT_TRAINING_SESSIONS} sessions of {STAT_NAMES[spot['stat']]}."
        tile = TILES[self.adventure.area["tiles"][y][x]]
        return f"{tile['name']} — {tile['about']}"

    # Who an NPC is, and whether the selected fighter has beaten it yet
    def npcText(self, npc):
        adventure = self.adventure
        text = f"{adventure.npcName(npc)} (Lv {adventure.npcLevel(npc)})"
        if self.selected is None:
            return text
        if adventure.hasBeaten(self.selected, npc):
            return text + f": {self.selected} has beaten it. Fight it again for practice."
        return text + f": {self.selected} still has to beat it."

    def onTeamClick(self, event):
        for top, bottom, name in self.teamRows:
            if top <= event.y <= bottom:
                self.selected = name
                self.redraw()
                return

    def onActionClick(self, kind):
        try:
            event = self.adventure.doAction(self.selected, kind, self.characters)
        except ValueError as error:
            self.hint.config(text=str(error))
            return
        self.handleEvent(event)

    def onFightClick(self, npcId):
        try:
            event = self.adventure.fightNPC(self.selected, npcId)
        except ValueError as error:
            self.hint.config(text=str(error))
            return
        self.handleEvent(event)

    # Challenges a rival, then asks their player whether they accept. Refusing costs the rival a
    # little XP and pushes them back a tile; accepting starts the duel
    def onChallengeClick(self, target):
        adventure = self.adventure
        try:
            event = adventure.challenge(self.selected, target)
        except ValueError as error:
            self.hint.config(text=str(error))
            return
        self.handleEvent(event)
        self.askToAccept()

    def askToAccept(self):
        adventure = self.adventure
        challenger, target = adventure.challenged["challenger"], adventure.challenged["target"]
        rival = adventure.member(target)
        them, us = self.characters[challenger], self.characters[target]
        accept = messagebox.askyesno(
            f"{rival['player']}, you've been challenged!",
            f"{challenger} (Lv {them.level}, {adventure.hp(challenger, self.characters)}/{maxHP(them)} HP) "
            f"challenges {target} (Lv {us.level}, {adventure.hp(target, self.characters)}/{maxHP(us)} HP) to a duel!\n\n"
            f"{rival['player']}, do you accept?\n\n"
            f"The winner gets XP and the loser is carried back to town. "
            f"Refusing costs {target} up to {REFUSE_XP} XP and pushes them back a tile.",
            parent=self.frame)
        self.handleEvent(adventure.answerChallenge(accept, self.characters))

    # After every move or action: save, then redraw. If the fighter took on an NPC, the battle
    # starts; if a challenge was accepted, the duel does
    def handleEvent(self, event):
        self.onChange(self.adventure)
        self.redraw()
        if event.get("battle"):
            self.startBattle(event["name"], event["battle"])
        elif event.get("duel"):
            self.startDuel(event["duel"]["challenger"], event["duel"]["target"])

    # Opens the battle with the fighter's adventure HP and mana. When it ends, finishBattle puts
    # what they have left back on the adventure (unless it was a rematch), gives XP or sends them
    # back to town, and saves
    def startBattle(self, name, battle):
        enemy = battle["enemy"]
        adventure = self.adventure

        def onBattleFinished(result):
            event = adventure.finishBattle(name, result, battle, self.characters)
            self.onChange(adventure)
            if self.frame.winfo_exists():
                self.redraw()
            return event

        BattleWindow(self.frame, self.characters[name], enemy, adventure.hp(name, self.characters),
                     adventure.mp(name, self.characters), onBattleFinished, rare=battle["rare"],
                     rematch=battle["rematch"])

    # Opens the duel with both fighters' adventure HP and mana. When it ends, finishDuel puts what
    # they have left back, gives the winner XP and sends the loser to town; the fight goes into the
    # fight history and the game saves
    def startDuel(self, challenger, target):
        adventure = self.adventure
        names = [challenger, target]

        def onDuelFinished(result):
            event = adventure.finishDuel(result, self.characters)
            if self.onFight:
                self.onFight(event["history"])
            self.onChange(adventure)
            if self.frame.winfo_exists():
                self.redraw()
            return event

        DuelWindow(self.frame, [self.characters[name] for name in names],
                   [adventure.member(name)["player"] for name in names],
                   [adventure.hp(name, self.characters) for name in names],
                   [adventure.mp(name, self.characters) for name in names], onDuelFinished)

    def onEndTurnClick(self):
        self.adventure.endTurn()
        self.onChange(self.adventure)
        self.selectFirstFighter()
        self.redraw()
        self.showTurnBanner()

    def onQuitClick(self):
        if not messagebox.askyesno("Quit adventure", "End this adventure for everyone?\n\n"
                                   "Fighters keep the XP and stats they earned, but the map, HP and day are lost."):
            return
        self.adventure = None
        self.selected = None
        self.onChange(None)
        self.show()
