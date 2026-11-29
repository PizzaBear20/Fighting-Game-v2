import tkinter as tk
from tkinter import ttk, messagebox

from core.battle import maxMana
from core.moves import (BLOCKS, MAX_BLOCKS, MAX_MOVE_NAME_LENGTH, blockPoints, describeBlock, makeBlock, makeMove,
                        moveCost, movePoints, randomMoveName, settingValueLabel)
from ui import theme
from ui.drawing import darker, lighter, mix

# Everything on this screen is built from the block registry in core/moves.py, so a block
# added there with addBlock() shows up here with no changes


# A copy of the block with every setting filled in. Blocks the game doesn't know are left as they are
def fillBlock(block):
    if block["effect"] not in BLOCKS:
        return dict(block)
    return makeBlock(**block)


class MoveCreatorWindow:
    CARDS_WIDTH = 440
    CARDS_HEIGHT = 420
    BUDGET_WIDTH = 250
    SLIDER_LENGTH = 190

    # onSave(move) is called after the move is saved onto the character. index is the move
    # being edited, or None to make a new one
    def __init__(self, parent, character, onSave, index=None):
        self.character = character
        self.onSave = onSave
        self.index = index
        if index is None:
            self.original = makeMove("", [])
        else:
            self.original = character.specialMoves[index]
        # copies, so nothing changes on the fighter until Save. Every setting gets filled in, in
        # case the block got new settings after this move was made
        self.startMove = makeMove(self.original["name"], [fillBlock(block) for block in self.original["blocks"]])
        self.blocks = [dict(block) for block in self.startMove["blocks"]]
        self.cards = []           # one dict of widgets for each block, in order
        self.paletteRows = []     # (frame, widgets) for each block you can add

        self.window = tk.Toplevel(parent)
        if index is None:
            self.window.title(f"New Move for {character.name}")
        else:
            self.window.title(f"Edit {self.original['name']}")
        self.window.configure(bg=theme.BG)
        self.window.resizable(False, False)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.cancel)

        # ----- left: blocks you can add -----
        palettePanel, paletteBody = theme.panel(self.window, "Blocks")
        palettePanel.grid(row=0, column=0, padx=(16, 8), pady=16, sticky="ns")
        theme.label(paletteBody, "Click a block to add it.\nBlocks happen in order.", fg=theme.MUTED,
                    font=theme.SMALL_FONT, justify="left").pack(anchor="w", pady=(0, 10))
        for block in BLOCKS.values():
            self.addPaletteRow(paletteBody, block)

        # ----- middle: the move -----
        movePanel, moveBody = theme.panel(self.window, "Move")
        movePanel.grid(row=0, column=1, padx=8, pady=16, sticky="nsew")

        nameRow = tk.Frame(moveBody, bg=theme.PANEL)
        nameRow.pack(fill="x")
        theme.label(nameRow, "Name", fg=theme.MUTED, font=theme.SMALL_FONT).pack(side="left", padx=(0, 8))
        self.nameVar = tk.StringVar(value=self.original["name"])
        self.nameEntry = theme.entry(nameRow, width=MAX_MOVE_NAME_LENGTH)
        self.nameEntry.config(textvariable=self.nameVar)
        self.nameEntry.pack(side="left", fill="x", expand=True, ipady=4)
        ttk.Button(nameRow, text="🎲", style="Small.TButton", width=3, command=self.randomName).pack(side="left", padx=(8, 0))
        self.nameVar.trace_add("write", lambda *args: self.refreshSummary())
        tk.Frame(moveBody, bg=theme.BORDER, height=1).pack(fill="x", pady=12)

        # the block cards scroll when there are more than fit
        cardsArea = tk.Frame(moveBody, bg=theme.PANEL)
        cardsArea.pack(fill="both", expand=True)
        self.cardsCanvas = tk.Canvas(cardsArea, width=self.CARDS_WIDTH, height=self.CARDS_HEIGHT, bg=theme.PANEL,
                                     highlightthickness=0)
        self.cardsCanvas.pack(side="left", fill="both", expand=True)
        cardsScroll = ttk.Scrollbar(cardsArea, orient="vertical", command=self.cardsCanvas.yview)
        cardsScroll.pack(side="right", fill="y")
        self.cardsCanvas.config(yscrollcommand=cardsScroll.set)
        self.cardsFrame = tk.Frame(self.cardsCanvas, bg=theme.PANEL)
        self.cardsCanvas.create_window(0, 0, window=self.cardsFrame, anchor="nw", width=self.CARDS_WIDTH)
        self.cardsFrame.bind("<Configure>", lambda event: self.cardsCanvas.config(scrollregion=self.cardsCanvas.bbox("all")))
        self.window.bind("<MouseWheel>", lambda event: self.cardsCanvas.yview_scroll(-1 * event.delta, "units"))

        # ----- right: what it costs and does -----
        summaryPanel, summaryBody = theme.panel(self.window, "Summary")
        summaryPanel.grid(row=0, column=2, padx=(8, 16), pady=16, sticky="ns")
        self.budgetCanvas = tk.Canvas(summaryBody, width=self.BUDGET_WIDTH, height=34, bg=theme.PANEL, highlightthickness=0)
        self.budgetCanvas.pack(anchor="w")
        self.costLabel = theme.label(summaryBody, font=theme.BOLD_FONT, fg=theme.STAT_COLORS["mana"])
        self.costLabel.pack(anchor="w", pady=(10, 0))
        self.maxManaLabel = theme.label(summaryBody, fg=theme.MUTED, font=theme.SMALL_FONT, justify="left",
                                        wraplength=self.BUDGET_WIDTH)
        self.maxManaLabel.pack(anchor="w")
        self.slotsLabel = theme.label(summaryBody, fg=theme.MUTED, font=theme.SMALL_FONT)
        self.slotsLabel.pack(anchor="w", pady=(6, 0))

        theme.label(summaryBody, "WHAT IT DOES", fg=theme.MUTED, font=theme.HEADING_FONT).pack(anchor="w", pady=(16, 6))
        self.describeText = theme.textBox(summaryBody, height=9, width=26)
        self.describeText.pack(anchor="w", fill="x")
        self.describeText.tag_config("name", foreground=theme.TEXT, font=theme.BOLD_FONT)
        self.describeText.tag_config("muted", foreground=theme.MUTED)
        for block in BLOCKS.values():
            self.describeText.tag_config(block["id"], foreground=block["color"])
        self.problemLabel = theme.label(summaryBody, font=theme.BOLD_FONT, justify="left", wraplength=self.BUDGET_WIDTH)
        self.problemLabel.pack(anchor="w", pady=(12, 0))

        # ----- bottom buttons -----
        buttonRow = tk.Frame(self.window, bg=theme.BG)
        buttonRow.grid(row=1, column=0, columnspan=3, sticky="ew", padx=16, pady=(0, 16))
        ttk.Button(buttonRow, text="Clear Blocks", command=self.clearBlocks).pack(side="left")
        if index is not None:
            ttk.Button(buttonRow, text="Reset", command=self.reset).pack(side="left", padx=(8, 0))
        self.saveButton = ttk.Button(buttonRow, text="Save Move", style="Accent.TButton", command=self.save)
        self.saveButton.pack(side="right")
        ttk.Button(buttonRow, text="Cancel", command=self.cancel).pack(side="right", padx=8)

        self.window.bind("<Escape>", lambda event: self.cancel())
        self.nameEntry.bind("<Return>", lambda event: self.save())

        self.buildCards()
        self.nameEntry.focus_set()
        self.window.grab_set()  # finish the move before going back to the main window

    # ---------- the block palette ----------

    def addPaletteRow(self, parent, block):
        row = tk.Frame(parent, bg=theme.PANEL_LIGHT, cursor="hand2")
        row.pack(fill="x", pady=(0, 6))
        stripe = tk.Frame(row, bg=block["color"], width=5)
        stripe.pack(side="left", fill="y")
        text = tk.Frame(row, bg=theme.PANEL_LIGHT)
        text.pack(side="left", fill="x", expand=True, padx=10, pady=6)
        nameLabel = tk.Label(text, text=f"+ {block['name']}", bg=theme.PANEL_LIGHT, fg=block["color"], font=theme.BOLD_FONT)
        nameLabel.pack(anchor="w")
        # what the weakest version does, like "freezes the enemy for 1 turn"
        hintLabel = tk.Label(text, text=describeBlock(makeBlock(block["id"])), bg=theme.PANEL_LIGHT, fg=theme.MUTED,
                             font=theme.SMALL_FONT, wraplength=170, justify="left")
        hintLabel.pack(anchor="w")
        widgets = [row, text, nameLabel, hintLabel]
        for widget in widgets:
            widget.bind("<Button-1>", lambda event, effect=block["id"]: self.addBlock(effect))
            widget.bind("<Enter>", lambda event, widgets=widgets: self.hoverPaletteRow(widgets, True))
            widget.bind("<Leave>", lambda event, widgets=widgets: self.hoverPaletteRow(widgets, False))
        self.paletteRows.append((block, widgets))

    def hoverPaletteRow(self, widgets, isOver):
        if self.isFull():
            return
        color = theme.BORDER if isOver else theme.PANEL_LIGHT
        for widget in widgets:
            widget.config(bg=color)

    # Grays out the palette once the move has as many blocks as it can hold
    def drawPalette(self):
        full = self.isFull()
        for block, (row, text, nameLabel, hintLabel) in self.paletteRows:
            for widget in (row, text, nameLabel, hintLabel):
                widget.config(bg=theme.PANEL if full else theme.PANEL_LIGHT, cursor="" if full else "hand2")
            nameLabel.config(fg=mix(block["color"], theme.PANEL, 0.6) if full else block["color"])
            hintLabel.config(fg=theme.BORDER if full else theme.MUTED)

    def isFull(self):
        return len(self.blocks) >= MAX_BLOCKS

    # ---------- the block cards ----------

    # Rebuilds every card. Used when blocks are added, removed or moved around
    def buildCards(self):
        for child in self.cardsFrame.winfo_children():
            child.destroy()
        self.cards = []
        if not self.blocks:
            theme.label(self.cardsFrame, "No blocks yet.\nClick a block on the left to add it.", fg=theme.MUTED,
                        justify="center").pack(pady=60)
        for position, block in enumerate(self.blocks):
            self.buildCard(position, block)
        self.drawPalette()
        self.refreshSummary()

    def buildCard(self, position, block):
        # a block that was taken out of the game can only be removed
        info = BLOCKS.get(block["effect"], {"name": block["effect"], "color": theme.MUTED, "settings": {}})
        card = tk.Frame(self.cardsFrame, bg=theme.PANEL_LIGHT)
        card.pack(fill="x", pady=(0, 8))
        tk.Frame(card, bg=info["color"], width=5).pack(side="left", fill="y")
        body = tk.Frame(card, bg=theme.PANEL_LIGHT)
        body.pack(side="left", fill="x", expand=True, padx=10, pady=8)

        header = tk.Frame(body, bg=theme.PANEL_LIGHT)
        header.pack(fill="x")
        theme.label(header, f"{position + 1}. {info['name']}", fg=info["color"], font=theme.BOLD_FONT).pack(side="left")
        lastButton = None
        for text, command, enabled in (("✕", lambda: self.removeBlock(position), True),
                                       ("↓", lambda: self.moveBlock(position, 1), position < len(self.blocks) - 1),
                                       ("↑", lambda: self.moveBlock(position, -1), position > 0)):
            button = ttk.Button(header, text=text, style="Card.TButton", width=2, command=command)
            button.pack(side="right", padx=(4, 0))
            if not enabled:
                button.state(["disabled"])
        pointsLabel = theme.label(header, fg=theme.MUTED, font=theme.SMALL_FONT)
        pointsLabel.pack(side="right", padx=(0, 8))
        describeLabel = theme.label(body, font=theme.SMALL_FONT, anchor="w", justify="left", wraplength=self.CARDS_WIDTH - 40)
        describeLabel.pack(fill="x", pady=(2, 6))

        cardWidgets = {"points": pointsLabel, "describe": describeLabel, "block": block, "color": info["color"]}
        for name, setting in info["settings"].items():
            row = tk.Frame(body, bg=theme.PANEL_LIGHT)
            row.pack(fill="x", pady=2)
            theme.label(row, name.capitalize(), fg=theme.MUTED, font=theme.SMALL_FONT, width=7, anchor="w").pack(side="left")
            if "choices" in setting:
                self.addChoiceSetting(row, block, name, setting, cardWidgets)
            else:
                self.addNumberSetting(row, block, name, setting, cardWidgets)
        self.cards.append(cardWidgets)
        self.refreshCard(cardWidgets)

    # A slider with - and + buttons for fine steps
    def addNumberSetting(self, row, block, name, setting, cardWidgets):
        value = tk.IntVar(value=block[name])
        ttk.Button(row, text="−", style="Card.TButton", width=2,
                   command=lambda: value.set(max(setting["min"], value.get() - 1))).pack(side="left")
        # the slider handle is the block's color
        color = cardWidgets["color"]
        tk.Scale(row, from_=setting["min"], to=setting["max"], orient=tk.HORIZONTAL, variable=value, showvalue=False,
                 length=self.SLIDER_LENGTH, bg=color, troughcolor=theme.BG, highlightthickness=0, bd=0,
                 activebackground=lighter(color, 0.3), sliderrelief="flat", sliderlength=16, width=12).pack(side="left", padx=6)
        ttk.Button(row, text="+", style="Card.TButton", width=2,
                   command=lambda: value.set(min(setting["max"], value.get() + 1))).pack(side="left")
        valueLabel = theme.label(row, str(block[name]), font=theme.BOLD_FONT, width=4, anchor="e")
        valueLabel.pack(side="left")

        def onChange(*args):
            block[name] = value.get()
            valueLabel.config(text=str(block[name]))
            self.refreshCard(cardWidgets)
            self.refreshSummary()
        value.trace_add("write", onChange)
        cardWidgets[f"var_{name}"] = value  # keeps the variable alive

    # A row of buttons, one for each choice, with the picked one lit up
    def addChoiceSetting(self, row, block, name, setting, cardWidgets):
        buttons = {}

        def draw():
            for choice, button in buttons.items():
                picked = choice == block[name]
                button.config(bg=theme.BLUE if picked else theme.PANEL, fg="#ffffff" if picked else theme.MUTED)

        def pick(choice):
            block[name] = choice
            draw()
            self.refreshCard(cardWidgets)
            self.refreshSummary()

        for choice in setting["choices"]:
            button = tk.Label(row, text=settingValueLabel(setting, choice), font=theme.SMALL_FONT, padx=8, pady=3,
                              cursor="hand2")
            button.pack(side="left", padx=(0, 4))
            button.bind("<Button-1>", lambda event, choice=choice: pick(choice))
            buttons[choice] = button
        draw()

    def refreshCard(self, cardWidgets):
        block = cardWidgets["block"]
        cardWidgets["points"].config(text=f"{blockPoints(block):.1f} pts")
        cardWidgets["describe"].config(text=describeBlock(block))

    # ---------- the summary ----------

    def currentMove(self):
        return makeMove(self.nameVar.get(), [dict(block) for block in self.blocks])

    def refreshSummary(self):
        move = self.currentMove()
        budget = self.character.moveBudget()
        points = movePoints(move) if self.blocks else 0
        self.drawBudget(points, budget)

        cost = moveCost(move) if self.blocks else 0
        mostMana = maxMana(self.character.mana)
        self.costLabel.config(text=f"Mana cost  {cost} MP")
        if cost > mostMana:
            self.maxManaLabel.config(text=f"{self.character.name} can only hold {mostMana} MP, so this move can't be "
                                          f"used in fights yet. Train mana!", fg=theme.GOLD)
        else:
            self.maxManaLabel.config(text=f"{self.character.name} can hold up to {mostMana} MP", fg=theme.MUTED)

        used = len(self.character.specialMoves) + (1 if self.index is None else 0)
        self.slotsLabel.config(text=f"{used}/{self.character.moveSlots()} move slots  ·  "
                                    f"{len(self.blocks)}/{MAX_BLOCKS} blocks")

        name = move["name"].strip() or "Unnamed move"
        lines = [(f"★ {name}\n", "name")]
        if not self.blocks:
            lines.append(("Add blocks to see what the move does.", "muted"))
        for position, block in enumerate(self.blocks):
            if position:
                lines.append((", then ", "muted"))
            lines.append((describeBlock(block), block["effect"]))
        theme.setText(self.describeText, lines)

        problem = self.character.moveProblem(move, self.index)
        if problem:
            self.problemLabel.config(text=f"✕ {problem}", fg=theme.RED)
            self.saveButton.state(["disabled"])
        else:
            self.problemLabel.config(text="✓ Ready to save!", fg=theme.GREEN)
            self.saveButton.state(["!disabled"])

    # A bar showing how much of the budget the move uses. It turns red when it goes over
    def drawBudget(self, points, budget):
        canvas = self.budgetCanvas
        canvas.delete("all")
        width = self.BUDGET_WIDTH
        if points > budget:
            color = theme.RED
        elif points == budget:
            color = theme.GOLD
        else:
            color = theme.GREEN
        canvas.create_text(0, 9, text="Points", anchor="w", fill=theme.MUTED, font=theme.SMALL_FONT)
        canvas.create_text(width, 9, text=f"{points} / {budget}", anchor="e", fill=color, font=theme.BOLD_FONT)
        canvas.create_rectangle(0, 22, width, 32, fill=theme.PANEL_LIGHT, outline="")
        fillRight = width * min(points, budget) / budget
        if fillRight > 0:
            canvas.create_rectangle(0, 22, fillRight, 32, fill=color, outline="")
        if points > budget:
            # the part over the budget sticks out as a darker stripe at the end
            canvas.create_rectangle(width - 6, 20, width, 34, fill=darker(theme.RED, 0.3), outline="")

    # ---------- changing the move ----------

    def addBlock(self, effect):
        if self.isFull():
            return
        self.blocks.append(makeBlock(effect))
        self.buildCards()
        # show the new block at the bottom
        self.window.update_idletasks()
        self.cardsCanvas.yview_moveto(1)

    def removeBlock(self, position):
        self.blocks.pop(position)
        self.buildCards()

    # direction is -1 for up, 1 for down
    def moveBlock(self, position, direction):
        other = position + direction
        self.blocks[position], self.blocks[other] = self.blocks[other], self.blocks[position]
        self.buildCards()

    def clearBlocks(self):
        if self.blocks and messagebox.askyesno("Clear blocks?", "Take every block off this move?", parent=self.window):
            self.blocks = []
            self.buildCards()

    def reset(self):
        self.nameVar.set(self.startMove["name"])
        self.blocks = [dict(block) for block in self.startMove["blocks"]]
        self.buildCards()

    # A random name that none of the fighter's other moves has
    def randomName(self):
        taken = {move["name"].lower() for index, move in enumerate(self.character.specialMoves) if index != self.index}
        name = randomMoveName()
        while name.lower() in taken or len(name) > MAX_MOVE_NAME_LENGTH:
            name = randomMoveName()
        self.nameVar.set(name)

    # ---------- closing ----------

    def close(self):
        self.window.destroy()

    def cancel(self):
        if self.currentMove() != self.startMove:
            if not messagebox.askyesno("Discard changes?", "Close without saving this move?", parent=self.window):
                return
        self.close()

    def save(self):
        try:
            move = self.character.saveMove(self.currentMove(), self.index)
        except ValueError as error:
            messagebox.showerror("Can't save this move", str(error), parent=self.window)
            return
        self.close()
        self.onSave(move)
