import random
import tkinter as tk
from tkinter import ttk

from core.battle import statusLabel, describeStatus
from core.fight import simulateFight
from core.leveling import awardFightXP, describeRewards
from core.moves import BLOCKS, STAT_LABELS, describeMove, moveCost, moveColor, blockColor
from ui import theme
from ui.drawing import drawArena, drawFighter as drawLook, readable

# The arena where a fight is drawn and animated: both fighters, their health and mana bars,
# shields and statuses, and an animation for every kind of battle event. It never changes a
# fight's result, it only shows it. FightWindow (auto fights) is built on it, and ui/battle.py's
# Adventure fight windows are FightWindows.
#
# A window using it calls setupScene() with the Battle's fighter snapshots, places self.canvas,
# and sets self.logText to a text box for the fight log. Animations are generators that yield
# how many milliseconds to wait; put one in self.animation and call step() to play it
class FightScene:
    WIDTH = 760
    HEIGHT = 420
    GROUND = 340
    BAR_WIDTH = 300
    KO_COLOR = "#7d7d8c"
    SKY = "#20243a"
    MP_COLOR = "#b47cff"
    SHIELD_COLOR = "#ff9f43"
    CRIT_COLOR = "#ff8c42"
    DODGE_COLOR = "#7fd6ff"
    HEAL_COLOR = "#4cd964"
    DEFEND_COLOR = "#7fd6ff"
    RED_TEXT = "#ff5c5c"
    BURN_COLOR = BLOCKS["burn"]["color"]
    FREEZE_COLOR = BLOCKS["freeze"]["color"]

    # Makes the canvas inside parent (the window places it) and the state the drawing needs
    def setupScene(self, parent, fighters):
        self.fighters = fighters
        # text and aura colors come from each fighter's body color
        self.colors = [readable(fighter['look']['bodyColor']) for fighter in self.fighters]
        # what the health bars call each fighter. Windows can change these, e.g. to add a level
        self.titles = [fighter['name'] for fighter in self.fighters]
        self.canvas = tk.Canvas(parent, width=self.WIDTH, height=self.HEIGHT, bg=self.SKY, highlightthickness=0)

        # Where each fighter is and what they are doing
        self.homeX = [270, 490]
        self.x = [-60, self.WIDTH + 60]  # start off screen and walk in
        self.facing = [1, -1]            # 1 = facing right, -1 = facing left
        self.poses = ["stand", "stand"]  # stand, punch, hit, down, win
        self.flash = [False, False]
        self.lift = [0, 0]               # how high off the ground (for dodging)
        self.shownHP = [fighter['startHP'] for fighter in self.fighters]
        self.shownMP = [fighter['startMP'] for fighter in self.fighters]
        self.shownShield = [0, 0]
        self.shownStatuses = [[], []]    # burns, freezes, buffs and debuffs shown under each fighter
        self.shownDefending = [False, False]

        self.eventsLogged = 0
        self.afterId = None
        self.animation = None

        self.drawArena()
        self.drawHealthBars()
        self.drawFighter(0)
        self.drawFighter(1)

    # How much faster than normal the animation plays
    def animationSpeed(self):
        return 1

    # Runs the next frame of the animation. Animations "yield" how many milliseconds to wait
    def step(self):
        try:
            delay = next(self.animation)
        except StopIteration:
            self.afterId = None
            return
        self.afterId = self.canvas.after(max(1, int(delay / self.animationSpeed())), self.step)

    def stopAnimation(self):
        if self.afterId is not None:
            self.canvas.after_cancel(self.afterId)
            self.afterId = None
        if self.animation is not None:
            self.animation.close()

    # ---------- drawing ----------

    def drawArena(self):
        drawArena(self.canvas, self.WIDTH, self.HEIGHT, self.GROUND)

    def drawHealthBars(self):
        c = self.canvas
        c.delete("hud")
        for i in (0, 1):
            fighter = self.fighters[i]
            if i == 0:
                barLeft = 30
            else:
                barLeft = self.WIDTH - 30 - self.BAR_WIDTH
            barRight = barLeft + self.BAR_WIDTH
            percent = max(0, self.shownHP[i]) / fighter['maxHP']

            if percent > 0.5:
                barColor = "#4cd964"
            elif percent > 0.25:
                barColor = "#ffcc00"
            else:
                barColor = "#ff3b30"

            c.create_rectangle(barLeft, 40, barRight, 62, fill="#111320", outline="#cfd3e6", width=2, tags="hud")
            fillWidth = (self.BAR_WIDTH - 4) * percent
            if fillWidth > 0:
                # player 1's bar drains towards the left, player 2's towards the right
                if i == 0:
                    c.create_rectangle(barLeft + 2, 42, barLeft + 2 + fillWidth, 60, fill=barColor, outline="", tags="hud")
                else:
                    c.create_rectangle(barRight - 2 - fillWidth, 42, barRight - 2, 60, fill=barColor, outline="", tags="hud")

            # mana bar under the health bar
            c.create_rectangle(barLeft, 67, barRight, 75, fill="#111320", outline="#5a5f78", tags="hud")
            mpWidth = (self.BAR_WIDTH - 2) * self.shownMP[i] / fighter['maxMP']
            if mpWidth > 0:
                if i == 0:
                    c.create_rectangle(barLeft + 1, 68, barLeft + 1 + mpWidth, 74, fill=self.MP_COLOR, outline="", tags="hud")
                else:
                    c.create_rectangle(barRight - 1 - mpWidth, 68, barRight - 1, 74, fill=self.MP_COLOR, outline="", tags="hud")

            hpText = f"HP {round(max(0, self.shownHP[i]))} / {fighter['maxHP']}"
            mpText = f"MP {round(self.shownMP[i])} / {fighter['maxMP']}"
            if i == 0:
                c.create_text(barLeft, 28, text=self.titles[i], anchor="w", fill=self.colors[i], font=("Helvetica", 15, "bold"), tags="hud")
                c.create_text(barRight, 28, text=hpText, anchor="e", fill="#cfd3e6", font=("Helvetica", 11), tags="hud")
                c.create_text(barLeft, 84, text=mpText, anchor="w", fill=self.MP_COLOR, font=("Helvetica", 9), tags="hud")
            else:
                c.create_text(barRight, 28, text=self.titles[i], anchor="e", fill=self.colors[i], font=("Helvetica", 15, "bold"), tags="hud")
                c.create_text(barLeft, 28, text=hpText, anchor="w", fill="#cfd3e6", font=("Helvetica", 11), tags="hud")
                c.create_text(barRight, 84, text=mpText, anchor="e", fill=self.MP_COLOR, font=("Helvetica", 9), tags="hud")

    # Draws a fighter with their own look in their current pose
    def drawFighter(self, i):
        tag = f"fighter{i}"
        self.canvas.delete(tag)
        x = self.x[i]
        g = self.GROUND - self.lift[i]
        drawLook(self.canvas, x, g, self.fighters[i]['look'], self.facing[i], self.poses[i], tag=tag, flash=self.flash[i])
        badgeY = g + 22
        if self.shownShield[i] > 0 and self.poses[i] != "down":
            self.canvas.create_oval(x - 62, g - 160, x + 62, g + 12, outline=self.SHIELD_COLOR, width=3, tags=tag)
            self.canvas.create_text(x, badgeY, text=f"Shield {self.shownShield[i]}", fill=self.SHIELD_COLOR, font=("Helvetica", 10, "bold"), tags=tag)
            badgeY += 15
        if self.shownDefending[i] and self.poses[i] != "down":
            self.canvas.create_text(x, badgeY, text="DEFENDING", fill=self.DEFEND_COLOR, font=("Helvetica", 10, "bold"), tags=tag)
            badgeY += 15
        if self.shownStatuses[i] and self.poses[i] != "down":
            self.drawStatuses(i, x, badgeY, tag)
        if self.poses[i] == "down":
            self.canvas.create_text(x, g - 70, text=self.fighters[i]['name'], fill=self.KO_COLOR, font=("Helvetica", 12, "bold"), tags=tag)
        else:
            self.canvas.create_text(x, g - 168, text=self.fighters[i]['name'], fill=self.colors[i], font=("Helvetica", 12, "bold"), tags=tag)

    # One row of status labels like "BURN 2  +4 STR 3", centered under the fighter
    def drawStatuses(self, i, x, y, tag):
        c = self.canvas
        rowTag = f"statusRow{i}"
        left = 0
        for status in self.shownStatuses[i]:
            item = c.create_text(left, y, text=statusLabel(status), anchor="w", fill=blockColor(status),
                                 font=("Helvetica", 9, "bold"), tags=(tag, rowTag))
            bbox = c.bbox(item)
            left = bbox[2] + 8
        c.move(rowTag, x - (left - 8) / 2, 0)

    def announce(self, text, color="#ffd34d"):
        c = self.canvas
        c.delete("announce")
        c.create_text(self.WIDTH / 2 + 3, 98, text=text, fill="#000000", font=("Helvetica", 34, "bold"), tags="announce")
        c.create_text(self.WIDTH / 2, 95, text=text, fill=color, font=("Helvetica", 34, "bold"), tags="announce")

    def log(self, text):
        self.logText.config(state=tk.NORMAL)
        self.logText.insert(tk.END, text + "\n")
        self.logText.see(tk.END)
        self.logText.config(state=tk.DISABLED)

    def logEvent(self, event):
        attackerIndex = event['attacker']
        attacker = self.fighters[attackerIndex]['name']
        defenderIndex = 1 - attackerIndex
        defender = self.fighters[defenderIndex]['name']
        hpLeft = event['hp'][defenderIndex]
        move = event['move']
        sentences = []
        if event['burn']:
            sentences.append(f"{attacker} takes {event['burn']} burn damage ({event['hp'][attackerIndex]} HP left)")

        if event['kind'] == 'burnedOut':
            sentences.append(f"{attacker} is knocked out!")
        elif event['kind'] == 'frozen':
            sentences.append(f"{attacker} is frozen and can't move!")
        elif event['kind'] == 'defend':
            sentences.append(f"{attacker} braces for the next attack")
        elif event['kind'] == 'run':
            sentences.append(f"{attacker} runs away!")
        elif event['kind'] == 'runFailed':
            sentences.append(f"{attacker} tries to run but can't get away!")
        elif event['kind'] == 'dodge':
            sentences.append(f"{attacker} attacks but {defender} dodges!")
        elif move is None:
            if event['kind'] == 'crit':
                text = f"CRITICAL HIT! {attacker} hits {defender} for {event['damage']} damage"
            else:
                text = f"{attacker} hits {defender} for {event['damage']} damage"
            sentences.append(text + self.hitsNote(event, defender, hpLeft))
        else:
            sentences.append(f"{attacker} uses {move['name']}!")
            hits = event['hits']
            if hits:
                landed = [hit for hit in hits if not hit['dodged']]
                if not landed:
                    sentences.append(f"{defender} dodges it")
                else:
                    text = f"{defender} takes {event['damage']} damage"
                    if len(landed) > 1:
                        text += f" in {len(landed)} hits"
                    if any(hit['crit'] for hit in landed):
                        text = "CRITICAL! " + text
                    if len(landed) < len(hits):
                        text += f" ({len(hits) - len(landed)} dodged)"
                    sentences.append(text + self.hitsNote(event, defender, hpLeft))
            if event['heal']:
                sentences.append(f"{attacker} heals {event['heal']} HP ({event['hp'][attackerIndex]} HP)")
            if event['shieldGain']:
                sentences.append(f"{attacker} raises a {event['shieldGain']} point shield")
            for applied in event['applied']:
                sentences.append(describeStatus(applied['status'], self.fighters[applied['target']]['name']))

        for ended in event['ended']:
            name = self.fighters[ended['target']]['name']
            sentence = f"{name}'s {BLOCKS[ended['status']['effect']]['name'].lower()} wore off"
            # two burns running out together only need one line
            if sentence not in sentences:
                sentences.append(sentence)

        text = ""
        for sentence in sentences:
            if text:
                text += " " if text.endswith(("!", ".")) else ". "
            text += sentence
        self.log(text)
        self.eventsLogged += 1

    # Blocked damage and HP left, added to the end of a line about hits
    def hitsNote(self, event, defender, hpLeft):
        text = ""
        if event['blocked']:
            text += f" ({event['blocked']} blocked by shield)"
        if hpLeft == 0:
            text += f". {defender} is knocked out!"
        else:
            text += f" ({hpLeft} HP left)"
        return text

    # ---------- animation ----------

    # Both fighters walk in from the sides to their spots
    def playWalkIn(self):
        startX = list(self.x)
        frames = 30
        for frame in range(1, frames + 1):
            for i in (0, 1):
                self.x[i] = startX[i] + (self.homeX[i] - startX[i]) * frame / frames
                self.drawFighter(i)
            yield 25

    # Shows the title (like "Zed VS Bob") and logs both fighters' stats and moves
    def playIntro(self, title):
        self.announce(title)
        for fighter in self.fighters:
            self.log(f"{fighter['name']}: {fighter['maxHP']} HP, {fighter['attack']} strength, {fighter['defense']} defense, "
                     f"{fighter['speed']} speed, {fighter['battleIQ']} battle IQ, {fighter['maxMP']} MP")
            for move in fighter['moves'][:3]:
                self.log(f"   ★ {move['name']} ({moveCost(move)} MP): {describeMove(move)}")
            if len(fighter['moves']) > 3:
                self.log(f"   ...and {len(fighter['moves']) - 3} more special moves")
        yield 1000

        self.announce("FIGHT!", "#ff5c5c")
        yield 700
        self.canvas.delete("announce")

    # Plays one turn's event from the battle
    def playEvent(self, event):
        attacker = event['attacker']
        move = event['move']
        self.shownMP = list(event['mp'])
        self.drawHealthBars()
        if event['burn']:
            yield from self.playBurn(attacker, event)

        if event['kind'] == 'frozen':
            self.logEvent(event)
            yield from self.playFrozen(attacker)
        elif event['kind'] == 'burnedOut':
            self.logEvent(event)
        elif event['kind'] == 'defend':
            self.logEvent(event)
            self.shownDefending = list(event['defending'])
            self.drawFighter(attacker)
            yield from self.popText(attacker, "DEFEND!", self.DEFEND_COLOR)
        elif event['kind'] == 'run':
            # the window plays the running away itself (see playRunAway), since it ends the battle
            self.logEvent(event)
        elif event['kind'] == 'runFailed':
            self.logEvent(event)
            yield from self.playRunFailed(attacker)
        else:
            if move is not None:
                yield from self.castMove(attacker, move)
            self.logEvent(event)
            # a move's blocks are shown in this order: heal, shield, hits, then new statuses
            if event['heal']:
                yield from self.playHeal(attacker, event)
            if event['shieldGain']:
                yield from self.playShield(attacker, event)
            if event['hits']:
                yield from self.playAttack(event)
            if event['applied']:
                yield from self.playStatuses(event)

        self.shownShield = list(event['shield'])
        self.shownStatuses = event['statuses']
        self.shownDefending = list(event['defending'])
        for i in (0, 1):
            self.drawFighter(i)
        yield 150

    # Text pops up over a fighter and floats away
    def popText(self, i, text, color):
        popup = self.floatText(i, text, color)
        for frame in range(12):
            self.canvas.move(popup, 0, -2)
            yield 35
        self.canvas.delete(popup)

    # The fighter turns to run, then stumbles back to face the fight
    def playRunFailed(self, i):
        popup = self.floatText(i, "CAN'T ESCAPE!", self.RED_TEXT)
        self.facing[i] = -self.facing[i]
        for frame in range(1, 7):
            self.x[i] = self.homeX[i] + self.facing[i] * frame * 4
            self.canvas.move(popup, 0, -2)
            self.drawFighter(i)
            yield 30
        self.facing[i] = -self.facing[i]
        for frame in range(5, -1, -1):
            self.x[i] = self.homeX[i] - self.facing[i] * frame * 4
            self.canvas.move(popup, 0, -2)
            self.drawFighter(i)
            yield 30
        self.canvas.delete(popup)

    # The fighter turns around and runs off their side of the screen
    def playRunAway(self, i):
        self.facing[i] = -self.facing[i]
        self.poses[i] = "stand"
        target = -80 if self.homeX[i] < self.WIDTH / 2 else self.WIDTH + 80
        startX = self.x[i]
        frames = 18
        for frame in range(1, frames + 1):
            self.x[i] = startX + (target - startX) * frame / frames
            self.drawFighter(i)
            yield 25

    # The loser staggers and falls, then "K.O.!"
    def playKnockout(self, loser):
        self.poses[loser] = "hit"
        self.drawFighter(loser)
        yield 250
        self.poses[loser] = "down"
        self.drawFighter(loser)
        self.announce("K.O.!", "#ff5c5c")
        yield 900

    # Puts both fighters back on their spots with nothing moving, showing the battle's last event.
    # The winner (0, 1 or None) gets the "win" pose and a knocked-out loser stays down
    def showFinalPoses(self, events, winner, knockout):
        self.canvas.delete("temp")
        for i in (0, 1):
            self.x[i] = self.homeX[i]
            self.flash[i] = False
            self.lift[i] = 0
            if events:
                self.shownHP[i] = events[-1]['hp'][i]
                self.shownMP[i] = events[-1]['mp'][i]
                self.shownShield[i] = events[-1]['shield'][i]
                self.shownStatuses[i] = events[-1]['statuses'][i]
                self.shownDefending[i] = False
            if winner is None:
                self.poses[i] = "stand"
            elif i == winner:
                self.poses[i] = "win"
            elif knockout:
                self.poses[i] = "down"
            else:
                self.poses[i] = "stand"
            self.drawFighter(i)
        self.drawHealthBars()

    # The move's name flashes up and the fighter glows in the move's color
    def castMove(self, i, move):
        c = self.canvas
        x = self.x[i]
        g = self.GROUND
        color = moveColor(move, self.colors[i])
        c.create_text(x + 2, g - 212, text=move['name'], fill="#000000", font=("Helvetica", 16, "bold"), tags="temp")
        c.create_text(x, g - 214, text=move['name'], fill=color, font=("Helvetica", 16, "bold"), tags="temp")
        for frame in range(12):
            c.delete("aura")
            size = 40 + (frame % 6) * 5
            c.create_oval(x - size, g - 140 - frame % 6, x + size, g + 8, outline=color, width=3, tags=("aura", "temp"))
            c.tag_lower("aura", f"fighter{i}")
            yield 45
        c.delete("temp")

    def playHeal(self, i, event):
        c = self.canvas
        x = self.x[i]
        g = self.GROUND
        healText = c.create_text(x, g - 190, text=f"+{event['heal']}", fill=self.HEAL_COLOR, font=("Helvetica", 22, "bold"), tags="temp")
        startHP = self.shownHP[i]
        endHP = event['hp'][i]
        frames = 14
        for frame in range(1, frames + 1):
            # little green sparkles float up
            sparkleX = x + random.randint(-40, 40)
            sparkleY = g - random.randint(10, 140)
            c.create_oval(sparkleX - 3, sparkleY - 3, sparkleX + 3, sparkleY + 3, fill=self.HEAL_COLOR, outline="", tags="temp")
            c.move(healText, 0, -2)
            self.shownHP[i] = startHP + (endHP - startHP) * frame / frames
            self.drawHealthBars()
            yield 35
        c.delete("temp")

    def playShield(self, i, event):
        c = self.canvas
        x = self.x[i]
        g = self.GROUND
        c.create_text(x, g - 190, text=f"+{event['shieldGain']} SHIELD", fill=self.SHIELD_COLOR, font=("Helvetica", 18, "bold"), tags="temp")
        # the shield grows out from the fighter
        for frame in range(1, 9):
            c.delete("ring")
            size = 62 * frame / 8
            c.create_oval(x - size, g - 74 - size * 1.4, x + size, g - 74 + size * 1.4, outline=self.SHIELD_COLOR, width=3, tags=("ring", "temp"))
            yield 35
        self.shownShield[i] = event['shield'][i]
        self.drawFighter(i)
        yield 300
        c.delete("temp")

    # Text floats up over a fighter
    def floatText(self, i, text, color, size=18):
        return self.canvas.create_text(self.x[i], self.GROUND - 190, text=text, fill=color, font=("Helvetica", size, "bold"), tags="temp")

    # The burned fighter flashes and loses HP at the start of their turn
    def playBurn(self, i, event):
        c = self.canvas
        burnText = self.floatText(i, f"-{event['burn']} BURN", self.BURN_COLOR)
        startHP = self.shownHP[i]
        endHP = max(0, startHP - event['burn'])
        frames = 12
        for frame in range(1, frames + 1):
            # little flames flicker around the fighter
            flameX = self.x[i] + random.randint(-35, 35)
            flameY = self.GROUND - random.randint(10, 130)
            c.create_oval(flameX - 4, flameY - 6, flameX + 4, flameY + 6, fill=self.BURN_COLOR, outline="", tags="temp")
            self.flash[i] = frame <= 3
            c.move(burnText, 0, -2)
            self.shownHP[i] = startHP + (endHP - startHP) * frame / frames
            self.drawFighter(i)
            self.drawHealthBars()
            yield 35
        self.flash[i] = False
        self.shownHP[i] = event['hp'][i]
        self.drawFighter(i)
        c.delete("temp")

    # An icy box around the fighter while they lose their turn
    def playFrozen(self, i):
        c = self.canvas
        x = self.x[i]
        g = self.GROUND
        self.floatText(i, "FROZEN!", self.FREEZE_COLOR)
        c.create_rectangle(x - 50, g - 165, x + 50, g + 8, outline=self.FREEZE_COLOR, width=3, tags="temp")
        for frame in range(8):
            c.delete("shiver")
            shiver = 3 if frame % 2 == 0 else -3
            c.create_rectangle(x - 54 + shiver, g - 169, x + 54 + shiver, g + 12, outline=self.FREEZE_COLOR, dash=(4, 4), tags=("shiver", "temp"))
            yield 50
        c.delete("temp")

    # Each new burn, freeze, buff or debuff pops up over the fighter it was put on
    def playStatuses(self, event):
        c = self.canvas
        for applied in event['applied']:
            status = applied['status']
            if status['effect'] == 'burn':
                text = "BURN!"
            elif status['effect'] == 'freeze':
                text = "FREEZE!"
            else:
                sign = "+" if status['effect'] == 'buffStat' else "-"
                text = f"{sign}{status['amount']} {STAT_LABELS[status['stat']].upper()}"
            popup = self.floatText(applied['target'], text, blockColor(status))
            for frame in range(10):
                c.move(popup, 0, -2)
                yield 35
            c.delete(popup)
        self.shownStatuses = event['statuses']
        for i in (0, 1):
            self.drawFighter(i)

    def playAttack(self, event):
        attacker = event['attacker']
        defender = 1 - attacker

        # attacker dashes in and throws a punch
        attackStart = self.x[attacker]
        target = self.x[defender] - self.facing[attacker] * 80
        frames = 7
        for frame in range(1, frames + 1):
            self.x[attacker] = attackStart + (target - attackStart) * frame / frames
            if frame >= 4:
                self.poses[attacker] = "punch"
            self.drawFighter(attacker)
            yield 25

        for number, hit in enumerate(event['hits']):
            if number > 0:
                # pull back and swing again
                self.poses[attacker] = "stand"
                self.drawFighter(attacker)
                yield 60
                self.poses[attacker] = "punch"
                self.drawFighter(attacker)
            if hit['dodged']:
                yield from self.playDodge(defender)
            else:
                yield from self.playImpact(event, hit)
        self.shownHP[defender] = event['hp'][defender]
        self.drawHealthBars()

        # attacker goes back to their spot
        self.poses[attacker] = "stand"
        returnStart = self.x[attacker]
        frames = 8
        for frame in range(1, frames + 1):
            self.x[attacker] = returnStart + (self.homeX[attacker] - returnStart) * frame / frames
            self.drawFighter(attacker)
            yield 20

    # The defender hops back out of the way
    def playDodge(self, defender):
        c = self.canvas
        dodgeText = c.create_text(self.x[defender], self.GROUND - 190, text="DODGE!", fill=self.DODGE_COLOR, font=("Helvetica", 20, "bold"), tags="temp")
        defenderStart = self.x[defender]
        frames = 12
        for frame in range(1, frames + 1):
            if frame <= frames / 2:
                amount = frame
            else:
                amount = frames - frame
            self.x[defender] = defenderStart - self.facing[defender] * amount * 7
            self.lift[defender] = amount * 6
            c.move(dodgeText, 0, -2)
            self.drawFighter(defender)
            yield 30
        self.x[defender] = defenderStart
        self.lift[defender] = 0
        self.drawFighter(defender)
        c.delete("temp")

    def playImpact(self, event, hit):
        c = self.canvas
        defender = 1 - event['attacker']
        g = self.GROUND
        move = event['move']
        damage = hit['damage']
        big = event['kind'] != 'hit' or hit['crit']
        if hit['crit']:
            color = self.CRIT_COLOR
            label = f"CRITICAL! -{damage}"
        elif move is not None:
            color = moveColor(move)
            label = f"-{damage}"
        else:
            color = "#ffdd57"
            label = f"-{damage}"
        if hit['blocked']:
            label += f"  ({hit['blocked']} blocked)"

        self.poses[defender] = "hit"
        self.flash[defender] = True
        hitX = self.x[defender] + self.facing[defender] * 14
        hitY = g - 86
        sparkSize = 34 if big else 22
        for angle in range(8):
            dx = [1, 0.7, 0, -0.7, -1, -0.7, 0, 0.7][angle]
            dy = [0, 0.7, 1, 0.7, 0, -0.7, -1, -0.7][angle]
            c.create_line(hitX + dx * 8, hitY + dy * 8, hitX + dx * sparkSize, hitY + dy * sparkSize, fill=color, width=4 if big else 3, tags=("spark", "temp"))
        damageText = c.create_text(self.x[defender], g - 190, text=label, fill=color, font=("Helvetica", 24 if big else 22, "bold"), tags="temp")

        defenderStart = self.x[defender]
        startHP = self.shownHP[defender]
        endHP = max(0, startHP - damage)
        frames = 12
        for frame in range(1, frames + 1):
            if frame == 3:
                self.flash[defender] = False
            if frame == 4:
                c.delete("spark")
            # knocked back a little, then steps back in
            if frame <= frames / 2:
                knockback = frame * (5 if big else 3)
            else:
                knockback = (frames - frame) * (5 if big else 3)
            self.x[defender] = defenderStart - self.facing[defender] * knockback
            self.shownHP[defender] = startHP + (endHP - startHP) * frame / frames
            c.move(damageText, 0, -3)
            self.drawFighter(defender)
            self.drawHealthBars()
            yield 30
        c.delete("temp")
        self.x[defender] = defenderStart
        if event['hp'][defender] > 0:
            self.poses[defender] = "stand"
            self.drawFighter(defender)



# A window that shows an auto fight from the Characters screen: the whole fight is worked out
# up front with simulateFight, then played back on a FightScene
class FightWindow(FightScene):
    # onFinish(historyEvent, rewards) is called once the fight has a result and both fighters
    # got their XP. rewards is the list from awardFightXP
    def __init__(self, parent, character1, character2, onFinish):
        self.characters = [character1, character2]
        self.onFinish = onFinish
        self.buildWindow(parent, simulateFight(character1, character2), f"{character1.name} vs {character2.name}")

    # Builds the window around a finished fight (simulateFight's result) and starts playing it.
    # Adventure fights (ui/battle.py) use this with their own result and title
    def buildWindow(self, parent, result, title):
        self.result = result
        self.events = result['events']
        self.recorded = False

        self.window = tk.Toplevel(parent)
        self.window.title(title)
        self.window.resizable(False, False)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.configure(bg=theme.BG)

        self.setupScene(self.window, result['fighters'])
        self.titles = self.barTitles()
        self.drawHealthBars()
        self.canvas.grid(row=0, column=0, columnspan=3)

        self.speedScale = tk.Scale(self.window, from_=1, to=5, orient=tk.HORIZONTAL, label="Speed", length=160,
                                   bg=theme.BG, fg=theme.TEXT, troughcolor=theme.PANEL_LIGHT, highlightthickness=0,
                                   activebackground=theme.BLUE, font=theme.SMALL_FONT, bd=0)
        self.speedScale.set(2)
        self.speedScale.grid(row=1, column=0, padx=12, pady=8, sticky="w")

        self.skipButton = ttk.Button(self.window, text="Skip to End", command=self.skip)
        self.skipButton.grid(row=1, column=1, padx=5, pady=8)

        closeButton = ttk.Button(self.window, text="Close", command=self.close)
        closeButton.grid(row=1, column=2, padx=12, pady=8, sticky="e")

        self.logText = theme.textBox(self.window, height=7, width=90)
        self.logText.config(font=theme.SMALL_FONT)
        self.logText.grid(row=2, column=0, columnspan=3, padx=12, pady=(0, 12), sticky="ew")

        self.animation = self.playFight()
        self.step()

    def animationSpeed(self):
        return self.speedScale.get()

    # What the health bars call each fighter
    def barTitles(self):
        return [fighter['name'] for fighter in self.fighters]

    # The whole fight, start to finish. Each "yield" is a pause in milliseconds between frames
    def playFight(self):
        yield from self.playWalkIn()
        yield from self.playOpening()
        for event in self.events:
            yield from self.playEvent(event)
        yield from self.playEnding()

    # What's shown after the walk-in, before the first turn
    def playOpening(self):
        yield from self.playIntro(f"{self.fighters[0]['name']}  VS  {self.fighters[1]['name']}")

    def playEnding(self):
        if self.result['knockout']:
            yield from self.playKnockout(1 - self.result['winner'])
        else:
            self.announce("TIME!", "#ff5c5c")
            yield 900
        self.showResult()

    # Puts everything in its final position, shows the winner and saves the result to history
    def showResult(self):
        winner = self.result['winner']
        self.showFinalPoses(self.events, winner, self.result['knockout'])

        if winner is None:
            self.announce("DRAW!", "#cfd3e6")
        else:
            self.announce(f"{self.fighters[winner]['name']} WINS!")
        self.skipButton.config(state=tk.DISABLED)
        self.recordResult()

    def recordResult(self):
        if self.recorded:
            return
        self.recorded = True
        name1 = self.fighters[0]['name']
        name2 = self.fighters[1]['name']
        winner = self.result['winner']
        if winner == 0:
            historyEvent = f"{name1} has won the fight against {name2}"
        elif winner == 1:
            historyEvent = f"{name2} has won the fight against {name1}"
        else:
            historyEvent = f"The fight between {name1} and {name2} ended in a draw"
        if winner is not None:
            if self.result['knockout']:
                historyEvent += " by knockout"
            else:
                historyEvent += " on points"
        self.log(historyEvent)
        rewards = awardFightXP(self.characters[0], self.characters[1], winner)
        self.log(describeRewards(rewards))
        for i, reward in enumerate(rewards):
            if reward['levelsGained'] and self.window.winfo_exists():
                self.canvas.create_text(self.homeX[i], self.GROUND - 190, text="LEVEL UP!", fill=theme.GOLD,
                                        font=("Helvetica", 18, "bold"), tags="temp")
        self.onFinish(historyEvent, rewards)

    def skip(self):
        if self.recorded:
            return
        self.stopAnimation()
        for event in self.events[self.eventsLogged:]:
            self.logEvent(event)
        self.showResult()

    def close(self):
        # closing early still counts the fight
        self.stopAnimation()
        self.recordResult()
        self.window.destroy()
