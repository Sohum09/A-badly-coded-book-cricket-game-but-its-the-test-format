import os
import random
import sys
import textwrap
import time

'''
Sohum's Book Cricket: Test Match edition

How a ball is decided (unchanged from the original):
  Dot balls are dynamic, see bowl_ball().
  Then a "page" from 0-10 is flipped:
    0      -> wicket (50% chance of a drop if conditions favour batting)
    1-4    -> that many runs
    5      -> 4,  6 -> 6
    7-9    -> 1 (slow outfield: 0-1, fast outfield: 1-2)
    10     -> 4, or a wicket if bowlers are on top / tail is in (slow outfield: 2-3)

Aggression (who the conditions favour):
   1 = bowler-friendly, 0 = balanced, -1 = batting-friendly

Pitches now wear over five days:
  NORMAL : balanced throughout.
  GREEN  : on days 1-2 every new ball swings (1 -> 0 -> -1 as it gets older).
           From day 2 it flattens towards (-1, 0).
  DRY    : batting-friendly early, starts turning on day 3, a minefield on days 4-5.
  FLAT   : a road for three days, a bit of life on days 4-5.
  RANDOM : one of the above, chosen after the toss. Max chaos!

Second and third new balls (every 80 overs) give the bowlers a lift for 8 overs.

Time: 5 days x 3 sessions x 30 overs.

Weather: each Test gets a forecast (Sunny, Mixed, Unsettled, Stormy); wet
venues (England, New Zealand, Sri Lanka, Ireland, Bangladesh, West Indies)
draw gloomier ones.
Rain can wash out whole days or sessions, delay a start, or stop play
partway through a session. Bad light can end the day early. Wet weather
tends to linger, so one rainy session makes the next more likely to be wet.

Outfield: Slow, Normal or Fast, chosen at random.

Squads: every XI is picked at random as 5-7 batters, 1-2 all-rounders and
2-5 bowlers (always 11). They bat in that order, the last batter keeps wicket.
Bowlers bat like tailenders (the page-10 wicket applies to them), so a side
with five bowlers has a long tail. Bowlers and all-rounders share the
bowling in spells; the two strike bowlers open and take every new ball.
'''

# ----------------------------------------------------------------------------
# Colours
# ----------------------------------------------------------------------------

def _supports_colour():
    if os.environ.get("NO_COLOR"):
        return False
    if not sys.stdout.isatty():
        return False
    if os.name == "nt":
        os.system("")  # switches on ANSI escape codes in the Windows console
    return True

USE_COLOUR = _supports_colour()
BOLD, DIM, RED, GREEN, YELLOW, BLUE, MAGENTA, CYAN = '1', '2', '31', '32', '33', '34', '35', '36'

def paint(text, *codes):
    if not USE_COLOUR or not codes:
        return str(text)
    return f"\033[{';'.join(codes)}m{text}\033[0m"

# Simulated balls go by this fast (seconds). Wickets get a dramatic pause.
SIM_DELAY = 0.012 if sys.stdout.isatty() else 0
WICKET_PAUSE = 0.6 if sys.stdout.isatty() else 0

_status_showing = False

def show_status(line):
    """Overwrite the live scoreboard line (used while simulating)."""
    global _status_showing
    if USE_COLOUR:
        print("\r" + line + "\033[K", end='', flush=True)
    else:
        print("\r" + line.ljust(120), end='', flush=True)
    _status_showing = True

def say(msg=""):
    """Print a normal line, clearing any live scoreboard line first."""
    global _status_showing
    if _status_showing:
        print("\r\033[K" if USE_COLOUR else "\r" + " " * 120 + "\r", end='')
        _status_showing = False
    print(msg)

def ask(prompt):
    global _status_showing
    _status_showing = False
    try:
        return input(prompt).strip().upper()
    except (EOFError, KeyboardInterrupt):
        print("\n" + paint("Match abandoned. The groundsman is not amused.", DIM))
        sys.exit(0)

def ask_choice(prompt, options):
    """Keep asking until the answer is one of options (accepts unique prefixes)."""
    while True:
        answer = ask(prompt)
        matches = [o for o in options if o.startswith(answer)] if answer else []
        if answer in options:
            return answer
        if len(matches) == 1:
            return matches[0]
        say(paint(f"  Please choose one of: {', '.join(options)}", YELLOW))

def banner(text, colour=CYAN):
    say()
    say(paint(f"{'-' * 30} {text} {'-' * 30}", BOLD, colour))

# ----------------------------------------------------------------------------
# Commentary
# ----------------------------------------------------------------------------

COMMENTARY = {
    "dot": [
        "Solid defence.", "Left alone outside off.", "Beaten! Just past the edge.",
        "Blocked back to the bowler.", "Shoulders arms.", "Played and missed!",
        "Tucked to short leg, no run.", "Ducks under a bouncer.",
        "Straight to mid-off.", "Inside edge onto the pad. Phew.",
    ],
    "1": [
        "Nudged into the leg side for one.", "Dropped at his feet, quick single.",
        "Worked off the hips for a single.", "Pushed to deep cover, one.",
        "Steered down to third man for a single.",
    ],
    "2": [
        "Driven into the gap, they come back for two.", "Good running, two more.",
        "Clipped through midwicket, they hustle back for the second.",
    ],
    "3": [
        "Chased down just inside the rope, three taken.",
        "Slow outfield holds it up, they run three.",
    ],
    "four": [
        "Cracking cover drive, races away!", "Pulled hard, one bounce into the rope.",
        "Edged... and it flies past the slips for FOUR!", "Glorious straight drive!",
        "Cut away fiercely, no stopping that.", "Flicked off the pads, beats the fielder.",
    ],
    "six": [
        "That's gone into the second tier!", "Stepped out and launched it!",
        "Hooked... and it's gone all the way!", "Huge! That's out of the ground!",
        "Slog sweep, into the crowd!",
    ],
    "dropped": [
        "DROPPED! A sitter at gully goes down!", "Put down at first slip! That's a life.",
        "Big appeal... NOT OUT! The batting side breathes again.",
        "Skied... and spilled! The bowler can't believe it.",
    ],
}

DISMISSALS = {
    "bowled":  ["Cleaned him up, middle stump cartwheeling!", "Through the gate! Bowled him!",
                "Played on! The bails go flying."],
    "caught":  ["Edged... and taken in the slips!", "Straight down long-on's throat!",
                "Brilliant catch at short leg!", "Uppish drive, snapped up at cover!",
                "Hooked... and caught on the fine-leg boundary!"],
    "caught keeper": ["Feathered through to the keeper!", "Thin edge, and the keeper does the rest!",
                      "Top-edged and the keeper settles under it!"],
    "caught & bowled": ["Chipped straight back. Caught and bowled!",
                        "Stunning reflex catch off his own bowling!"],
    "lbw":     ["Plumb LBW, the finger goes up!", "Trapped in front! No doubt about that one.",
                "Big appeal... and he's given! LBW."],
    "run out": ["Direct hit! He's short of his ground. Run out!", "Mix-up in the middle, run out!"],
    "stumped": ["Dragged out of the crease and stumped!", "Lightning work from the keeper, stumped!"],
}
DISMISSAL_WEIGHTS = {"bowled": 3, "caught": 6, "lbw": 3, "run out": 1, "stumped": 1}

def commentary_for(outcome, runs):
    if outcome == "runs":
        return fresh_line(COMMENTARY[str(runs)])
    return fresh_line(COMMENTARY[outcome])

_last_lines = {}

def fresh_line(pool):
    """Pick a line, avoiding the one used last time from the same pool."""
    key = id(pool)
    choices = [l for l in pool if l != _last_lines.get(key)] or pool
    line = random.choice(choices)
    _last_lines[key] = line
    return line

def make_dismissal(bowler, fielding):
    """Returns (commentary line, scorecard text, whether the bowler gets the wicket)."""
    kinds = list(DISMISSAL_WEIGHTS)
    kind = random.choices(kinds, weights=[DISMISSAL_WEIGHTS[k] for k in kinds])[0]
    b = bowler.name
    keeper = fielding.keeper
    if kind == "bowled":
        return fresh_line(DISMISSALS["bowled"]), f"b {b}", True
    if kind == "lbw":
        return fresh_line(DISMISSALS["lbw"]), f"lbw b {b}", True
    if kind == "stumped":
        return fresh_line(DISMISSALS["stumped"]), f"st {keeper.label} b {b}", True
    if kind == "run out":
        fielder = random.choice([p for p in fielding.players if p is not bowler])
        return fresh_line(DISMISSALS["run out"]), f"run out ({fielder.label})", False
    # Caught: sometimes the bowler, often the keeper, otherwise anyone else
    roll = random.random()
    if roll < 0.08:
        return fresh_line(DISMISSALS["caught & bowled"]), f"c & b {b}", True
    if roll < 0.38:
        return fresh_line(DISMISSALS["caught keeper"]), f"c {keeper.label} b {b}", True
    fielder = random.choice([p for p in fielding.players if p is not bowler and not p.keeper])
    return fresh_line(DISMISSALS["caught"]), f"c {fielder.label} b {b}", True

# ----------------------------------------------------------------------------
# The book: one ball
# ----------------------------------------------------------------------------

def bowl_ball(tail, aggression, outfield, inn_no, inn_balls):
    """Returns (runs, outcome). outcome is dot / runs / four / six / wicket / dropped.
    tail is True when a bowler is on strike or 8 wickets are down."""
    # Dynamic dot balls: tighter in the first innings' early overs
    dot_ball = random.randint(1, 10)
    if inn_no < 3 and inn_balls < random.randint(180, 300):
        if dot_ball > random.randint(1, 4):
            return 0, "dot"
    else:
        if dot_ball > random.randint(2, 5):
            return 0, "dot"

    val = random.randint(0, 10)

    if val == 0:
        if aggression == -1 and random.randint(0, 1) == 0:
            return 0, "dropped"
        return 0, "wicket"
    if 1 <= val <= 4:
        return val, ("four" if val == 4 else "runs")
    if val == 5:
        return 4, "four"
    if val == 6:
        return 6, "six"
    if 7 <= val <= 9:
        if outfield == -1:    # Slow
            r = random.randint(0, 1)
        elif outfield == 1:   # Fast
            r = random.randint(1, 2)
        else:
            r = 1
        return r, ("runs" if r else "dot")
    # val == 10
    if tail or aggression == 1:
        return 0, "wicket"
    if outfield == -1:        # Slow
        return random.randint(2, 3), "runs"
    return 4, "four"

# ----------------------------------------------------------------------------
# Conditions
# ----------------------------------------------------------------------------

PITCHES = ["NORMAL", "GREEN", "DRY", "FLAT"]
OUTFIELD_NAMES = {-1: "Slow", 0: "Normal", 1: "Fast"}
WET_VENUES = ["ENGLAND", "SRI LANKA", "NEW ZEALAND", "IRELAND", "BANGLADESH", "WEST INDIES"]

AGGRESSION_LABEL = {
    1:  ("Bowler-friendly", RED),
    0:  ("Balanced", YELLOW),
    -1: ("Batting-friendly", GREEN),
}

def base_aggression(pitch, day):
    """How the pitch plays on a given day, once the shine is off the ball."""
    if pitch == "NORMAL":
        return 0
    if pitch == "GREEN":
        return -1 if day == 1 else random.choice([-1, 0])
    if pitch == "DRY":
        if day <= 2:
            return random.choice([-1, 0])
        if day == 3:
            return random.choice([-1, 0, 0, 1])
        return random.choice([0, 1, 1])
    if pitch == "FLAT":
        if day <= 3:
            return -1
        return random.choice([-1, 0])
    return 0

def condition_message(pitch, new, reason):
    if reason == "new ball":
        return "The new ball is hooping around. Bowlers on top!"
    if new == 1:
        if pitch == "DRY":
            return "The pitch is turning square! Spinners are licking their lips."
        return "The ball is doing plenty now. Bowlers on top."
    if new == 0:
        return "Conditions have settled. An even contest."
    return "The pitch has flattened out. Good time to bat."

# ----------------------------------------------------------------------------
# The clock
# ----------------------------------------------------------------------------

class Clock:
    SESSION_BALLS = 180          # 30 overs
    DAY_BALLS = 540              # 90 overs
    TOTAL = 2700                 # 5 days
    SESSION_NAMES = ["Morning", "Afternoon", "Evening"]
    BREAK_NAMES = ["Lunch", "Tea", "Stumps"]

    def __init__(self, wet):
        self.elapsed = 0
        self.wet = wet

    @property
    def day(self):
        return min(self.elapsed // self.DAY_BALLS + 1, 5)

    @property
    def session(self):
        return (self.elapsed % self.DAY_BALLS) // self.SESSION_BALLS

    def is_over(self):
        return self.elapsed >= self.TOTAL

    def label(self):
        if self.is_over():
            return "Day 5, Stumps"
        return f"Day {self.day}, {self.SESSION_NAMES[self.session]}"

    def advance(self, n=1):
        """Move time on by n balls. Returns the breaks crossed as (day, break name)."""
        breaks = []
        for _ in range(n):
            self.elapsed += 1
            if self.elapsed % self.SESSION_BALLS == 0:
                d = (self.elapsed - 1) // self.DAY_BALLS + 1
                s = ((self.elapsed - 1) % self.DAY_BALLS) // self.SESSION_BALLS
                breaks.append((d, self.BREAK_NAMES[s]))
        return breaks

    def session_end(self):
        return (self.elapsed // self.SESSION_BALLS + 1) * self.SESSION_BALLS

# ----------------------------------------------------------------------------
# Weather
# ----------------------------------------------------------------------------

# Every Test gets a forecast. "rain" is the chance of rain in a session,
# "washout" the chance a whole day is lost, "light" the chance bad light
# cuts the evening session short. Rain in one session makes the next one
# (or the next day) more likely to be wet too, so bad spells cluster.
FORECASTS = {
    "Sunny":     {"rain": 0.03, "washout": 0.00, "light": 0.03, "colour": YELLOW,
                  "text": "Blue skies all week. Nothing will save the batters but their own bats."},
    "Mixed":     {"rain": 0.12, "washout": 0.05, "light": 0.08, "colour": CYAN,
                  "text": "Sunshine and the odd shower. Keep an eye on the sky."},
    "Unsettled": {"rain": 0.28, "washout": 0.15, "light": 0.15, "colour": BLUE,
                  "text": "Showers and gloom forecast. The covers will be busy."},
    "Stormy":    {"rain": 0.40, "washout": 0.30, "light": 0.20, "colour": BLUE,
                  "text": "Heavy rain forecast for most of the week. The groundstaff are already nervous."},
}
FORECAST_WEIGHTS = {
    True:  {"Sunny": 1.5, "Mixed": 3, "Unsettled": 3, "Stormy": 2.5},       # wet venues
    False: {"Sunny": 5, "Mixed": 3, "Unsettled": 1.5, "Stormy": 0.8},   # everywhere else
}

# ----------------------------------------------------------------------------
# Squads
# ----------------------------------------------------------------------------

# Every allowed (batters, all-rounders, bowlers) split. All add up to 11.
SQUAD_SHAPES = [(bat, ar, 11 - bat - ar)
                for bat in range(5, 8)
                for ar in range(1, 3)
                if 2 <= 11 - bat - ar <= 5]
assert all(sum(shape) == 11 for shape in SQUAD_SHAPES)

ROLE_NAMES = {"BAT": "Batter", "AR": "All-rounder", "BOWL": "Bowler"}

class Player:
    def __init__(self, name, role, team):
        self.name = name
        self.role = role             # BAT / AR / BOWL
        self.team = team
        self.keeper = False
        self.match_runs = 0
        self.match_wickets = 0

    @property
    def label(self):
        return ("†" if self.keeper else "") + self.name

    @property
    def tagged(self):
        """Name with team code, for commentary where both sides appear."""
        return f"{self.team.code} {self.name}"


def team_code(name):
    """South Africa -> SA, New Zealand -> NZ, India -> IND, England -> ENG."""
    words = name.split()
    return "".join(w[0] for w in words).upper() if len(words) > 1 else name[:3].upper()

def wrap_items(heading, items):
    """Wrap a comma-separated list without ever splitting an item across lines."""
    text = heading + ", ".join(i.replace(" ", " ") for i in items)
    return textwrap.fill(text, 100, initial_indent="  ", subsequent_indent="    ").replace(" ", " ")


class Team:
    def __init__(self, name, code=None):
        self.name = name
        self.code = code or team_code(name)
        self.shape = random.choice(SQUAD_SHAPES)
        self.players = []
        for role, count in zip(("BAT", "AR", "BOWL"), self.shape):
            for i in range(1, count + 1):
                self.players.append(Player(f"{ROLE_NAMES[role]} {i}", role, self))
        self.players[self.shape[0] - 1].keeper = True   # last specialist batter keeps

    @property
    def keeper(self):
        return next(p for p in self.players if p.keeper)

    def attack(self):
        return [p for p in self.players if p.role != "BAT"]

    def describe(self):
        bat, ar, bowl = self.shape
        say(f"{paint(self.name, BOLD)} XI: {bat} batters, {ar} all-rounder{'s' if ar > 1 else ''}, {bowl} bowlers")
        say(paint(wrap_items("", [f"{i}. {p.label}" for i, p in enumerate(self.players, 1)]), DIM))
        if bowl == 5:
            note = "A fearsome attack, but a long tail."
        elif bowl == 2:
            note = "Only two specialist bowlers. The all-rounders will have to work hard."
        elif bat == 7:
            note = "Batting deep, all the way down to number 7."
        else:
            note = ""
        if note:
            say(paint(f"  {note}", CYAN))


class BowlingPlan:
    """Decides who bowls each over: spells, rest, and the new ball."""

    def __init__(self, team):
        self.attack = team.attack()
        self.strike = [p for p in self.attack if p.role == "BOWL"][:2]
        self.priority = list(self.strike)    # these two open the bowling
        self.ends = [None, None]
        self.spell_left = [0, 0]
        self.last_over = {}

    def take_new_ball(self):
        self.priority = list(self.strike)
        self.spell_left = [0, 0]

    def bowler_for(self, over_idx):
        """Returns (bowler, whether this is a change at that end)."""
        end = over_idx % 2
        other = self.ends[1 - end]
        current = self.ends[end]
        if current is None or self.spell_left[end] <= 0:
            candidates = [p for p in self.attack if p is not other]   # nobody bowls two in a row
            pick = next((p for p in self.priority if p in candidates), None)
            if pick:
                self.priority.remove(pick)
            else:
                fresh = [p for p in candidates if p is not current] or candidates
                weights = [(3 if p.role == "BOWL" else 2) * (1 + min(10, over_idx - self.last_over.get(p, -10)))
                           for p in fresh]
                pick = random.choices(fresh, weights=weights)[0]
            self.ends[end] = pick
            self.spell_left[end] = random.randint(4, 8) if pick.role == "BOWL" else random.randint(3, 6)
        self.spell_left[end] -= 1
        self.last_over[self.ends[end]] = over_idx
        return self.ends[end], self.ends[end] is not current


class BatCard:
    def __init__(self):
        self.runs = self.balls = self.fours = self.sixes = 0
        self.how = None              # None while not out


class BowlCard:
    def __init__(self):
        self.balls = self.runs = self.wickets = self.maidens = 0
        self.over_runs = 0

    def overs(self):
        return f"{self.balls // 6}" if self.balls % 6 == 0 else f"{self.balls // 6}.{self.balls % 6}"

    def figures(self):
        return f"{self.overs()}-{self.maidens}-{self.runs}-{self.wickets}"

# ----------------------------------------------------------------------------
# Innings and match state
# ----------------------------------------------------------------------------

class Innings:
    def __init__(self, number, batting, bowling, follow_on=False, target=None):
        self.number = number
        self.batting = batting
        self.bowling = bowling
        self.follow_on = follow_on
        self.target = target
        self.runs = 0
        self.wickets = 0
        self.balls = 0
        self.end = None              # all_out / declared / target / time
        self.fow = []                # (wicket no, runs, player, overs)
        self.p_runs = self.p_balls = 0   # current partnership
        # Batting card, in the order players came in
        self.order = list(batting.players)
        self.bat = {}
        self.next_in = 0
        self.striker = self.bring_in()
        self.non_striker = self.bring_in()
        # Bowling card, in the order bowlers came on
        self.bowl = {}
        self.plan = BowlingPlan(bowling)
        self.over_log = []           # bowler of each over
        # Green-pitch new-ball phases (ball age at which swing fades)
        if number == 1:
            self.t0, self.t1 = random.randint(40, 60), random.randint(70, 90)
        else:
            self.t0, self.t1 = random.randint(30, 50), random.randint(60, 90)

    def overs(self, balls=None):
        b = self.balls if balls is None else balls
        return f"{b // 6}.{b % 6}"

    def bring_in(self):
        player = self.order[self.next_in]
        self.next_in += 1
        self.bat[player] = BatCard()
        return player

    def run_rate(self):
        return self.runs / (self.balls / 6) if self.balls else 0.0

    def score_text(self):
        if self.end == "all_out":
            return f"{self.runs} all out"
        if self.end == "declared":
            return f"{self.runs}/{self.wickets} dec"
        return f"{self.runs}/{self.wickets}"

    def summary(self):
        tag = " (f/o)" if self.follow_on else ""
        extra = ""
        if self.end == "time":
            extra = " (stumps)"
        if self.target:
            extra += f"  [target {self.target}]"
        return f"{self.batting.name}{tag} - {self.score_text()} ({self.overs()} ov){extra}"


class Match:
    def __init__(self, team1, team2, venue, pitch, outfield):
        self.team1, self.team2 = team1, team2
        self.venue = venue
        self.pitch = pitch
        self.outfield = outfield
        self.clock = Clock(wet=venue.upper() in WET_VENUES)
        self.innings = []
        self.base = base_aggression(pitch, 1)
        self.shown_aggression = None
        self.balls_lost = 0          # to rain and bad light
        weights = FORECAST_WEIGHTS[self.clock.wet]
        self.forecast = random.choices(list(weights), weights=list(weights.values()))[0]
        self.wet_spell = False       # did it rain last session?
        self.interrupt = None        # (at elapsed ball, balls lost, "rain"/"light", description)

    def global_balls(self):
        """(balls bowled, balls the weather allowed) - the old global ball count."""
        return sum(i.balls for i in self.innings), Clock.TOTAL - self.balls_lost

    def total_for(self, team):
        return sum(i.runs for i in self.innings if i.batting is team)

    def current_aggression(self, inn):
        age = inn.balls % 480
        if self.pitch == "GREEN" and self.clock.day <= 2:
            if age < inn.t0:
                return 1
            if age < inn.t1:
                return 0
        elif inn.balls >= 480 and age < 48:   # 2nd/3rd new ball, first 8 overs
            return min(1, self.base + 1)
        return self.base

    def announce_conditions(self, inn, reason=""):
        agg = self.current_aggression(inn)
        if agg != self.shown_aggression:
            label, colour = AGGRESSION_LABEL[agg]
            if self.shown_aggression is None:
                say(f"Conditions: {paint(label, BOLD, colour)}")
            else:
                say(paint(f"  >> {condition_message(self.pitch, agg, reason)} ({label})", colour))
            self.shown_aggression = agg

    def lose_time(self, balls):
        """Rain or bad light eats balls. Returns the breaks crossed."""
        balls = min(balls, Clock.TOTAL - self.clock.elapsed)
        self.balls_lost += balls
        return self.clock.advance(balls)

    def start_session(self):
        """Roll the weather for the session about to start (pitch wear too).
        Washed-out sessions and days are skipped here. Returns lines to print."""
        c = self.clock
        f = FORECASTS[self.forecast]
        lines = []
        self.interrupt = None
        while not c.is_over():
            self.base = base_aggression(self.pitch, c.day)
            day, session = c.day, c.session
            name = c.SESSION_NAMES[session].lower()
            rained_before = self.wet_spell
            self.wet_spell = False

            # The whole day?
            if session == 0 and random.random() < f["washout"] * (2 if rained_before else 1):
                lines.append(paint(f"  ☂ Persistent rain. Day {day} is washed out without a ball bowled.", BLUE, BOLD))
                self.lose_time(c.DAY_BALLS)
                lines.append(paint(f"  Stumps, Day {day} (no play).", CYAN))
                self.wet_spell = True
                continue

            # Rain at some point in this session?
            if random.random() < min(0.8, f["rain"] * (1.8 if rained_before else 1)):
                self.wet_spell = True
                roll = random.random()
                if roll < 0.3:
                    lines.append(paint(f"  ☂ Rain! The {name} session on Day {day} is washed out.", BLUE, BOLD))
                    self.lose_time(c.SESSION_BALLS)
                    lines.append(paint(f"  {c.BREAK_NAMES[session]}, Day {day} (no play).", CYAN))
                    continue
                if roll < 0.55:
                    lost, what = random.randint(10, 30) * 6, "Heavy rain sweeps in"
                else:
                    lost, what = random.randint(3, 10) * 6, "A passing shower"
                offset = random.randint(0, c.SESSION_BALLS - 1)
                if offset < 6:
                    lines.append(paint(f"  ☂ {what}. The start of the {name} session is delayed, "
                                       f"{lost // 6} overs lost.", BLUE, BOLD))
                    if self.lose_time(lost):
                        lines.append(paint(f"  {c.BREAK_NAMES[session]}, Day {day} (no play).", CYAN))
                        continue
                else:
                    self.interrupt = (c.elapsed + offset, lost, "rain", what)
                break

            # Gloom in the evening?
            if session == 2 and random.random() < f["light"] + (0.05 if c.wet else 0):
                lost = random.randint(4, 20) * 6
                self.interrupt = (c.session_end() - lost, lost, "light", "")
            break
        return lines

    def after_ball(self, inn):
        """Move the clock on one ball, handling interruptions and breaks.
        Returns (lines to print, whether a scheduled break was crossed)."""
        c = self.clock
        lines = []
        breaks = c.advance(1)
        score = f"{inn.batting.name} {inn.runs}/{inn.wickets} ({inn.overs()} ov)"
        if not breaks and self.interrupt and c.elapsed >= self.interrupt[0]:
            _, lost, kind, what = self.interrupt
            self.interrupt = None
            left = c.session_end() - c.elapsed
            lost = min(lost, left)
            lines.append("")
            if kind == "light":
                lines.append(paint(f"  ☁ Bad light! The umpires take the players off at {score}, "
                                   f"{lost // 6} overs early.", BLUE, BOLD))
            elif lost >= left:
                lines.append(paint(f"  ☂ {what}! The covers come on at {score}. "
                                   f"No more play this session.", BLUE, BOLD))
            else:
                lines.append(paint(f"  ☂ {what}! The covers come on at {score}. "
                                   f"{lost // 6} overs lost.", BLUE, BOLD))
            breaks = self.lose_time(lost)
            if not breaks:
                lines.append(paint("  ▶ The covers come off and play resumes.", CYAN))
        for d, name in breaks:
            lines.append("")
            lines.append(paint(f"  ⏸ {name}, Day {d}: {score}", CYAN, BOLD))
            if inn.wickets < 10:
                lines.append(paint(f"     {at_crease(inn)}", CYAN))
            if not c.is_over():
                lines += self.start_session()
                if not c.is_over():
                    lines.append(paint(f"  ▶ Play resumes: {c.label()} session", CYAN))
        return lines, bool(breaks)

    def announce_forecast(self):
        f = FORECASTS[self.forecast]
        say(f"Forecast: {paint(self.forecast, BOLD, f['colour'])}. {paint(f['text'], f['colour'])}")

    def scorecard(self):
        for inn in self.innings:
            say(f"  Innings {inn.number}: {inn.summary()}")

# ----------------------------------------------------------------------------
# Playing an innings
# ----------------------------------------------------------------------------

HELP = f"""
  {paint('Commands', BOLD)}
    Enter  bowl the next ball
    o      bowl out the rest of this over
    w      play on until the next wicket
    s      play on until the end of the session
    c      show the scorecard so far
    d      declare (not available while chasing)
    h      show this help
    q      quit the match
"""

def status_line(m, inn):
    score = paint(f"{inn.batting.name} {inn.runs}/{inn.wickets}", BOLD)
    parts = [f"{score} ({inn.overs()} ov)", f"RR {inn.run_rate():.2f}"]
    if inn.target:
        need = inn.target - inn.runs
        parts.append(paint(f"need {need}", MAGENTA, BOLD))
    elif inn.number > 1:
        balance = m.total_for(inn.batting) - m.total_for(inn.bowling)
        if balance > 0:
            parts.append(paint(f"lead by {balance}", GREEN))
        elif balance < 0:
            parts.append(paint(f"trail by {-balance}", RED))
        else:
            parts.append("scores level")
    parts.append(paint(m.clock.label(), DIM))
    return " | ".join(parts)

def at_crease(inn):
    out = []
    for p in (inn.striker, inn.non_striker):
        c = inn.bat[p]
        out.append(f"{p.label} {c.runs}* ({c.balls})")
    return "   ".join(out)

BAT_MILESTONES = {50: "FIFTY", 100: "HUNDRED", 150: "150", 200: "DOUBLE HUNDRED",
                  250: "250", 300: "TRIPLE HUNDRED"}

def print_scorecard(inn, live=False):
    title = f"{inn.batting.name}, Innings {inn.number}" + (" (following on)" if inn.follow_on else "")
    say()
    say(paint(f"  {title}", BOLD, CYAN))
    say(paint(f"  {'Batter':<16}{'':<32}{'R':>5}{'B':>6}{'4s':>5}{'6s':>4}{'SR':>8}", DIM))
    for p, c in inn.bat.items():
        how = c.how or ("batting" if live else "not out")
        sr = f"{100 * c.runs / c.balls:.1f}" if c.balls else "-"
        row = f"  {p.label:<16}{how:<32}{c.runs:>5}{c.balls:>6}{c.fours:>5}{c.sixes:>4}{sr:>8}"
        if c.runs >= 100:
            row = paint(row, MAGENTA, BOLD)
        elif c.runs >= 50:
            row = paint(row, GREEN)
        elif c.how is None:
            row = paint(row, BOLD)
        say(row)
    yet = [p.label for p in inn.order if p not in inn.bat]
    if yet:
        heading = "Yet to bat" if live else "Did not bat"
        say(wrap_items(f"{heading}: ", yet))
    say(paint(f"  Total: {inn.score_text()}  ({inn.overs()} ov, RR {inn.run_rate():.2f})", BOLD))
    if inn.fow:
        fow = [f"{w}-{r} ({p.name}, {o} ov)" for w, r, p, o in inn.fow]
        say(paint(wrap_items("Fall of wickets: ", fow), DIM))
    say()
    say(paint(f"  {'Bowler':<16}{'O':>7}{'M':>5}{'R':>6}{'W':>5}{'Econ':>8}", DIM))
    for p, c in inn.bowl.items():
        econ = f"{c.runs / (c.balls / 6):.2f}" if c.balls else "-"
        row = f"  {p.name:<16}{c.overs():>7}{c.maidens:>5}{c.runs:>6}{c.wickets:>5}{econ:>8}"
        say(paint(row, MAGENTA, BOLD) if c.wickets >= 5 else row)
    say()

def play_innings(m, number, batting, bowling, follow_on=False, target=None):
    inn = Innings(number, batting, bowling, follow_on, target)
    m.innings.append(inn)

    title = f"Innings {number}: {batting.name} batting"
    if follow_on:
        title += " (following on)"
    banner(title)
    if target:
        say(paint(f"{batting.name} need {target} to win. Survive until stumps on Day 5 to draw.", MAGENTA, BOLD))
    m.shown_aggression = None
    m.announce_conditions(inn)
    say(paint(f"{inn.striker.label} and {inn.non_striker.label} walk out to open the batting.", DIM))
    say(paint("Enter = next ball, h = help", DIM))

    mode = "ball"
    milestone = 100
    bowler = None
    while True:
        # Has the innings ended?
        if inn.wickets >= 10:
            inn.end = "all_out"
            break
        if target and inn.runs >= target:
            inn.end = "target"
            break
        if m.clock.is_over():
            inn.end = "time"
            break

        # Start of an over: pick the bowler
        over_idx = inn.balls // 6
        if inn.balls % 6 == 0 and len(inn.over_log) == over_idx:
            bowler, changed = inn.plan.bowler_for(over_idx)
            inn.over_log.append(bowler)
            if over_idx == 0:
                say(paint(f"{bowler.name} will open the bowling.", DIM))
            elif over_idx == 1:
                say(paint(f"{bowler.name} to share the new ball from the other end.", DIM))
            elif changed and mode in ("ball", "over"):
                say(paint(f"  Bowling change: {bowler.name} comes into the attack.", CYAN))

        # Take a command
        if mode == "ball":
            cmd = ask(status_line(m, inn) + "  > ")
            if cmd == "H":
                say(HELP)
                continue
            if cmd == "C":
                print_scorecard(inn, live=True)
                continue
            if cmd == "Q":
                if ask_choice("Really abandon the match? (Y/N) ", ["Y", "N"]) == "Y":
                    say(paint("Match abandoned.", DIM))
                    sys.exit(0)
                continue
            if cmd == "D":
                if target:
                    say(paint("  You can't declare while chasing. Keep batting, or play for the draw!", YELLOW))
                    continue
                if ask_choice(f"Declare at {inn.runs}/{inn.wickets}? (Y/N) ", ["Y", "N"]) == "Y":
                    inn.end = "declared"
                    break
                continue
            if cmd == "O":
                mode = "over"
            elif cmd == "W":
                mode = "wicket"
            elif cmd == "S":
                mode = "session"
            elif cmd != "":
                say(paint("  Unknown command. Press h for help.", YELLOW))
                continue

        # Bowl it
        striker = inn.striker
        tail = striker.role == "BOWL" or inn.wickets >= 8
        agg = m.current_aggression(inn)
        runs, outcome = bowl_ball(tail, agg, m.outfield, number, inn.balls)

        inn.balls += 1
        inn.runs += runs
        inn.p_runs += runs
        inn.p_balls += 1
        card = inn.bat[striker]
        before = card.runs
        card.balls += 1
        card.runs += runs
        striker.match_runs += runs
        if outcome == "four":
            card.fours += 1
        elif outcome == "six":
            card.sixes += 1
        bc = inn.bowl.setdefault(bowler, BowlCard())
        bc.balls += 1
        bc.runs += runs
        bc.over_runs += runs

        ball_no = f"{(inn.balls - 1) // 6}.{(inn.balls - 1) % 6 + 1}"
        prefix = f"{paint(f'{ball_no:>6}', DIM)}  {bowler.tagged} to {striker.tagged}: "
        wicket_fell = False

        if outcome == "wicket":
            wicket_fell = True
            line, how, to_bowler = make_dismissal(bowler, bowling)
            out = striker
            if how.startswith("run out") and random.random() < 0.4:
                out = inn.non_striker            # sent back, non-striker short
            oc = inn.bat[out]
            oc.how = how
            inn.wickets += 1
            if to_bowler:
                bc.wickets += 1
                bowler.match_wickets += 1
            inn.fow.append((inn.wickets, inn.runs, out, inn.overs()))
            say(f"{prefix}{paint('WICKET!', RED, BOLD)} {line}")
            say(paint(f"          {out.label} {how} {oc.runs} ({oc.balls})", RED, BOLD))
            say(paint(f"          {batting.name} {inn.runs}/{inn.wickets} ({inn.overs()} ov)  "
                      f"partnership {inn.p_runs} off {inn.p_balls}", RED))
            inn.p_runs = inn.p_balls = 0
            if to_bowler and bc.wickets == 5:
                say(paint(f"          ★ FIVE-FOR for {bowler.name}! {bc.figures()}", MAGENTA, BOLD))
            if to_bowler and bowler.match_wickets == 10:
                say(paint(f"          ★ TEN in the match for {bowler.name}!", MAGENTA, BOLD))
            if inn.wickets < 10:
                new = inn.bring_in()
                if out is striker:
                    inn.striker = new
                else:
                    inn.non_striker = new
                say(paint(f"          {new.label} comes to the crease.", DIM))
            if WICKET_PAUSE and mode != "ball":
                time.sleep(WICKET_PAUSE)
        elif outcome == "four":
            say(f"{prefix}{paint('FOUR!', GREEN, BOLD)} {commentary_for(outcome, runs)}")
        elif outcome == "six":
            say(f"{prefix}{paint('SIX!', MAGENTA, BOLD)} {commentary_for(outcome, runs)}")
        elif outcome == "dropped":
            say(f"{prefix}{paint(commentary_for(outcome, runs), YELLOW, BOLD)}")
        elif mode == "ball":
            text = commentary_for(outcome, runs)
            say(f"{prefix}{paint(text, DIM) if outcome == 'dot' else text}")

        # Batting milestones
        for mark, name in BAT_MILESTONES.items():
            if before < mark <= card.runs:
                say(paint(f"          ★ {name} for {striker.name}! {card.runs} off {card.balls} balls. "
                          f"The dressing room is on its feet.", GREEN, BOLD))
        if inn.runs >= milestone:
            say(paint(f"          {milestone} up for {batting.name}! Applause around the ground.", CYAN))
            while milestone <= inn.runs:
                milestone += 100

        # Batters cross on odd runs
        if runs % 2 == 1 and not wicket_fell:
            inn.striker, inn.non_striker = inn.non_striker, inn.striker

        # End of over
        over_done = inn.balls % 6 == 0
        if over_done:
            if bc.over_runs == 0:
                bc.maidens += 1
            bc.over_runs = 0
            if mode in ("ball", "over") and inn.wickets < 10:
                say(paint(f"          End of over {inn.balls // 6}: {batting.name} {inn.runs}/{inn.wickets}", DIM))
                say(paint(f"          {at_crease(inn)}   |   {bowler.name} {bc.figures()}", DIM))
            inn.striker, inn.non_striker = inn.non_striker, inn.striker

        # New ball
        if inn.balls % 480 == 0:
            say(paint(f"  ● New ball #{1 + inn.balls // 480} taken!", CYAN, BOLD))
            inn.plan.take_new_ball()
            m.announce_conditions(inn, "new ball")
        else:
            m.announce_conditions(inn)

        # Time moves on
        lines, breaks = m.after_ball(inn)
        for line in lines:
            say(line)
        if breaks and not m.clock.is_over():
            m.announce_conditions(inn)

        # Should a simulation stop here?
        if mode != "ball":
            if (mode == "over" and over_done) or (mode == "wicket" and wicket_fell) or (mode == "session" and breaks):
                mode = "ball"
            elif inn.wickets >= 10 or (target and inn.runs >= target) or m.clock.is_over():
                mode = "ball"
            else:
                show_status(status_line(m, inn))
                if SIM_DELAY:
                    time.sleep(SIM_DELAY)

    say()
    end_text = {
        "all_out": "all out",
        "declared": "declared",
        "target": "target reached",
        "time": "time runs out",
    }[inn.end]
    say(paint(f"End of innings {number} ({end_text}): {inn.summary()}", BOLD))
    print_scorecard(inn)
    return inn

# ----------------------------------------------------------------------------
# The match
# ----------------------------------------------------------------------------

def player_of_the_match(m, winner):
    pool = winner.players if winner else m.team1.players + m.team2.players
    best = max(pool, key=lambda p: p.match_runs + 20 * p.match_wickets)
    bits = []
    if best.match_runs:
        bits.append(f"{best.match_runs} runs")
    if best.match_wickets:
        bits.append(f"{best.match_wickets} wicket{'s' if best.match_wickets != 1 else ''}")
    return f"{best.label} ({best.team.name}): {', '.join(bits) or 'great fielding'}"

def legacy_line(m, inn, drawn):
    """One innings, worded exactly like the original game's end-of-match summary."""
    fo = " (f/o)" if inn.follow_on else ""
    if inn.end == "all_out":
        score = f"{inn.runs}{fo} all out"
    elif inn.number == 4:
        score = f"{inn.runs}/{inn.wickets}" + (" time-out" if inn.end == "time" else "")
    elif drawn:
        score = f"{inn.runs}/{inn.wickets}{fo} time-out/declared"
    else:
        score = f"{inn.runs}/{inn.wickets}{fo} declared"
    line = f"Innings {inn.number}: {inn.batting.name} - {score}"
    if inn.number == 4:
        line += f" (Target = {inn.target})"
    if inn.follow_on and len(m.innings) == 3 and not drawn:
        line += " (follow on)"
    return line

def finish(m, result, colour=GREEN, winner=None):
    drawn = winner is None and "drawn" in result
    say()
    say(paint("------------------------------------End of match----------------------------------", BOLD, MAGENTA))
    if drawn:
        say("Exhausted alloted global ball quota!")
    for inn in m.innings:
        say(legacy_line(m, inn, drawn))
    bowled, allowed = m.global_balls()
    say(f"Global Ball count = {bowled}/{allowed}")
    say(paint(f"({m.clock.label()})", DIM))
    say(paint(result, BOLD, colour))
    say(paint(f"Player of the Match: {player_of_the_match(m, winner)}", BOLD, YELLOW))

def match():
    say(paint("Welcome to Sohum's terrible book cricket game knockoff on Test Cricket powered by badly written code!", BOLD))
    say("What? It's a text based game, deal with it.")
    say()

    name1 = ""
    while not name1:
        name1 = ask("Enter Team 1: ").title()
    name2 = ""
    while not name2 or name2 == name1:
        name2 = ask("Enter Team 2: ").title()
    venue = ask(f"Host country (Enter for {name1}): ").title() or name1
    pitch = ask_choice("Select Pitch [NORMAL, GREEN, DRY, FLAT, RANDOM]: ", PITCHES + ["RANDOM"])
    outfield = random.choice([-1, 0, 1])
    say(f"Outfield: {paint(OUTFIELD_NAMES[outfield], BOLD)}")

    team1 = Team(name1)
    team2 = Team(name2)
    if team2.code == team1.code:            # e.g. Australia vs Austria
        team2.code = team2.name[:4].upper() if team2.name[:4].upper() != team1.code else team2.code + "2"
    say()
    say(paint("Today's line-ups († = wicketkeeper):", BOLD))
    team1.describe()
    team2.describe()

    toss_winner = random.choice([team1, team2])
    toss_loser = team2 if toss_winner is team1 else team1
    say(paint(f"\n{toss_winner.name} win the toss!", BOLD, YELLOW))
    choice = ask_choice("Bat or Bowl? ", ["BAT", "BOWL"])
    if choice == "BAT":
        first, second = toss_winner, toss_loser
    else:
        first, second = toss_loser, toss_winner
    say(f"{toss_winner.name} have chosen to {choice.lower()}.")

    if pitch == "RANDOM":
        pitch = random.choice(PITCHES)
        say(f"Random pitch selected: {paint(pitch, BOLD)}")

    m = Match(team1, team2, venue, pitch, outfield)
    if m.clock.wet and m.forecast != "Sunny":
        say(paint(f"Grey skies over {venue}. Rain could play a part in this one.", BLUE))
    m.announce_forecast()
    for msg in m.start_session():
        say(msg)

    # ---------- First innings of each side ----------
    inn1 = play_innings(m, 1, first, second)
    if inn1.end == "time":
        return finish(m, "Result: Match drawn.", YELLOW)

    inn2 = play_innings(m, 2, second, first)
    if inn2.end == "time":
        return finish(m, "Result: Match drawn.", YELLOW)

    banner("End of first innings", MAGENTA)
    m.scorecard()

    # ---------- Follow-on ----------
    follow_on = False
    if inn1.runs - inn2.runs > 200 and not m.clock.is_over():
        follow_on = ask_choice(f"{first.name} lead by {inn1.runs - inn2.runs}. Enforce the follow-on? (Y/N) ",
                               ["Y", "N"]) == "Y"
    third, third_bowling = (second, first) if follow_on else (first, second)

    # ---------- Third innings ----------
    inn3 = play_innings(m, 3, third, third_bowling, follow_on=follow_on)
    if inn3.end == "time":
        return finish(m, "Result: Match drawn.", YELLOW)

    batting4, bowling4 = third_bowling, third
    deficit = m.total_for(bowling4) - m.total_for(batting4)
    if deficit < 0:
        return finish(m, f"{batting4.name} wins by an innings and {-deficit} runs", winner=batting4)
    target = deficit + 1

    # ---------- Fourth innings ----------
    inn4 = play_innings(m, 4, batting4, bowling4, target=target)
    if inn4.end == "target":
        return finish(m, f"{batting4.name} wins by {10 - inn4.wickets} wickets.", winner=batting4)
    if inn4.end == "time":
        return finish(m, "Result: Match drawn.", YELLOW)
    if inn4.runs == target - 1:
        return finish(m, "Match is tied!", MAGENTA)
    return finish(m, f"{bowling4.name} wins by {target - 1 - inn4.runs} runs.", winner=bowling4)


if __name__ == "__main__":
    while True:
        match()
        if ask_choice("\nPlay again? (Y/N) ", ["Y", "N"]) == "N":
            say("Thanks for playing!")
            break
