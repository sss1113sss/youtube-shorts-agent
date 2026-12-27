"""Format v2 (channel analysis of 2026-12-19): one narrator, 40-65 seconds, three formats that
take turns, so the channel does not look like one template repeated three times a day.

Why (numbers from the analysis, see README "Format v2"):
- The old 100-140 s Ollie/Buddy dialogue stories got 0-6 views each; growing money-story
  channels (History Secrets USA, Behind the Fame, Drew Carrell) post 60-80 s narrated videos
  or very short 5-10 s ones. The video that worked best on our channel (a label myth, 359 views)
  was a short "check" of something people believe.
- Buddy's interruptions and the fixed sign-off line added 20-40 s where viewers swipe away.
- YouTube does not monetize "templated storylines" or "characters put in the same situation
  over and over with the same outcome", so the agent now rotates three different structures.

Topics (user, 2026-12-20): only finance, financial literacy and business ideas.

Formats (they take turns):
  lesson  one financial literacy idea explained with a concrete number (40-55 s)
  idea    one real small-business idea: how it makes money, rough costs, the catch (45-60 s)
  story   one true money/business story with a twist and a lesson (50-60 s)
  check   Ollie checks a money belief: claim, verdict, why, what to do (35-45 s)

Fresh hooks (2026-12-27 diagnosis): from Dec 20 to Dec 27 the channel got about 2-10 views a day
and most new Shorts stayed at 0 views. The model copied the examples in these prompts almost
word for word: "Three friends got $1,000..." 4 times in 5 days, pressure washing, bulk buying and
"a raise makes you poorer" twice each, the check examples (renting, credit score, bulk buying)
one after another. Near-identical videos are what YouTube treats as templated, repetitive
content and stops showing. So: the examples below describe a PATTERN, never a sentence to reuse;
the hook must be a statement with a number (questions like "Does X...?" got 0 views); and
too_similar() rejects a title or hook that overlaps an earlier video.
"""
import json
import os
import re

from .config import Config
from .writer import FALLBACK_MODELS, _chat, _client, _extract_json

FORMATS = ["race", "lesson", "idea", "story", "check"]

SYSTEM = """You are the head writer of "Ollie Checks", an English YouTube Shorts channel about
personal finance, financial literacy and business ideas: how money really works, the mistakes
that keep people broke, and real ways small businesses make money. One narrator,
Ollie (a calm, witty retired businessman), tells each video. You write for the ear: short spoken
sentences, concrete numbers, no filler, no greetings, no "did you know", no "in this video".
You never invent facts, numbers, dates, names or quotations: only well-documented events and
widely accepted facts. If you are not sure about a detail, leave it out. Many famous business
anecdotes are legends (a quote nobody can source, an exact sales jump, a reason "they thought it
was ugly"): state only what is documented, and mark a commonly told but unproven detail with
"reportedly" or leave it out. The channel is called Ollie CHECKS: one wrong fact in the comments
costs more than a weaker line.
Money rules: general education only, never personal financial, investment, tax or legal advice;
never name a stock, coin or fund to buy; never promise income ("make $10,000 a month"), and give
money figures as typical ranges with their catch; no get-rich-quick, no crypto or trading tips,
no gambling. You answer with JSON only."""

COMMON_RULES = """Rules for every line:
- One spoken sentence, max 14 words, so the picture changes every 2-4 seconds (the money Shorts
  that break out change the picture every 1.5-2.5 s). No line repeats what the viewer knows.
- Write numbers with digits and symbols ("$19 billion", "1876", "3x"), never in words: the hook
  is shown on screen and digits catch the eye.
- "image": a picture description for an illustrator, 10-25 English words, of THIS moment (people,
  objects, place, era, mood). Never text, letters, numbers, signs, receipts, screens, documents,
  newspapers or logos in the picture (they come out garbled). Never real brand names or real
  people's faces: describe people generically ("a young inventor in a 1950s workshop").
- "badge": where a year, amount, counter or the math matters, max 22 characters. Show the math
  on screen as the narrator says it, like the breakout money Shorts do: "365 x $10 = $3,650",
  "YEAR 20: $7,175", "$1,000 -> $620", "1997", "#3", "FALSE". 4-8 badges in total.
- People who appear in several lines keep a role name ("the Jar Guy", "the Spender") and the
  SAME look, described with the same words in every "image" ("a skinny man in a red striped
  shirt and blue cap"), so viewers can follow them.
- Title: max 55 characters, a concrete number or stake plus curiosity, true, not a lie, no emojis
  in the middle of words. It must make sense alone in the Shorts feed.
- Description: 1-2 sentences + 3-5 hashtags (#shorts #money #business ...) (see the description rule below).
- OLLIE'S OWN TAKE: exactly ONE line in the video is Ollie's personal opinion or a dry, self-ironic
  joke from his years in business ("I tried that in 1989. My accountant still sends me a card."),
  a line a generic AI script would never write. Different every video, never a fixed catchphrase,
  never a sign-off, and never a new fact or number: facts stay documented, the take is clearly his view.
  YouTube pays for channels with a person's own voice behind them, not for templated scripts.
- THE HOOK (line 1) decides whether viewers swipe: in the Shorts feed half of them are gone
  before second 3. Make it a STATEMENT, never a question ("Does...?", "Is...?", "Can...?",
  "Why...?" hooks got 0 views on this channel), never "You think..." / "Did you know" / "Most
  people", never a definition. It carries a concrete number or amount in its first 6 words and
  a stake the viewer feels (they lose money, someone got rich, a rule everybody follows is
  wrong). Line 2 raises the stakes or opens the loop at once ("And the bank counts on it."),
  never background or a definition: context comes after line 3.
- The title is a statement too, never a yes/no question, and promises the same thing as the hook
  in other words (the hook is not a copy of the title).
- Line 1 and its "image" show something already happening (money burning, a door slamming, a price
  tag flipping), never a person just standing or introducing the topic.
- Description: its first sentence repeats the title's promise in plain words people type into search
  ("How a $5 coffee habit costs $50,000 over 20 years"), so title, first frame and description say
  the same thing.
- No sign-off, no "follow for more", no "like and subscribe": viewers swipe away at a sign-off.
  The last line may be a question ("Which one are you?") and, at most, a share nudge ("Send this
  to someone who keeps cash in a jar.")."""

PROMPTS = {
    "race": """Write ONE race Short: two or three people start with the SAME money (the same
$1,000, the same salary, the same $2,000 to start a business) and make different, everyday
choices; we jump through time and watch what happens to each ({topic_line}). This is the
structure of money Shorts that broke out in December 2026 (same start, different choices, a
surprising winner). This channel ALREADY made "three friends got $1,000, the saver got poorer"
several times: never use three friends, never start with $1,000, and never make the saver /
inflation the twist again. Pick a different cast (two sisters, a couple, coworkers on the same
salary, a landlord vs a tenant, two food truck owners), a different starting amount or salary,
and a different money idea (debt interest, fees, renting tools vs buying, side income,
lifestyle creep, buying used vs new, a business reinvesting profits).

Structure:
1. HOOK (line 1, max 12 words): the surprising outcome as a contradiction with the amount
   (pattern: "same start, the 'smart' choice lost"; write your own words, never an earlier
   video's). Shown as big text on the first frame.
2. THE CHOICES (1 line per person): who does what, each with a role name and a fixed look.
3. THE RACE (5-8 lines): jump through time with a time badge ("YEAR 1", "YEAR 5", "YEAR 20" or
   "MONTH 3") and the money badge for each person. One setback or surprise in the middle (a
   crash, a repair, a price rise) and one short line of dialogue from a character.
4. THE REVEAL (1-2 lines): the final numbers side by side, and the one idea behind them
   (compounding, inflation, debt interest, owning vs renting tools, reinvesting).
5. LAST LINE: "Which one are you?" style question, optionally with a share nudge.
The math must be realistic and stated as an example with its assumption ("at about 7% a year,
the long-run average of the US stock market"), never as a promise.

Length: 12-17 lines, 105-140 words in total (45-60 seconds spoken).""",

    "story": """Write ONE story Short: a TRUE, well-documented story about money or business (a
founder, a deal, a costly money decision, how a small business grew) that most viewers have not
heard and that teaches a money lesson ({topic_line}).

Structure:
1. HOOK (line 1, max 9 words): the most surprising true outcome, with a number, amount or year.
   It is shown as big text on the first frame, so it must make sense alone.
   Pattern (write your own words): "[who] [did what] for [amount]", the outcome first.
2. CONTEXT (2-3 lines): who, when, what they wanted. Concrete year and place.
3. TENSION (3-5 lines): the decision, the deal or the mistake, step by step, with numbers.
   Around the middle, one line that opens a loop ("But the real problem was the contract.").
4. TWIST (2 lines): what happened next, true and ironic or surprising.
5. LAST LINE: one short line that sends the viewer back to the hook or asks them a direct
   question they want to answer in the comments ("Would you have sold?").

Length: 12-16 lines, 110-140 words in total (50-60 seconds spoken).""",

    "lesson": """Write ONE lesson Short: a single financial literacy idea that changes how
viewers handle money ({topic_line}). Pick an idea the channel has not covered (see the list of previous
videos below); ideas are everywhere in everyday money: card interest and minimum payments, BNPL,
subscriptions, car loans, the emergency fund, the 50/30/20 budget, paying yourself first,
lifestyle creep, fees, taxes on a raise, insurance deductibles, tipping, warranties.

Structure:
1. HOOK (line 1, max 9 words): a surprising number result of the idea, e.g. "$100 a month
   becomes $150,000 if you start at 25." It is shown as big text on the first frame.
2. THE IDEA (2-3 lines): what it is, in everyday words.
3. THE MATH (3-4 lines): one concrete worked example with round numbers (say which rate and
   how many years you assume; use realistic, clearly labelled assumptions).
4. THE CATCH or THE MISTAKE (1-2 lines): what most people get wrong.
5. LAST LINE: one simple first step anyone can take, or a direct question to the viewer.

Length: 10-14 lines, 95-125 words in total (40-55 seconds spoken).""",

    "idea": """Write ONE business idea Short: one real small-business model that ordinary people
actually run ({topic_line}). Vending machines, car detailing and pressure washing were already
made: choose something else (a laundromat, reselling thrift finds, a food truck, mobile
notary, junk removal, window cleaning, bounce-house rental, a cleaning service, lawn care,
tutoring, a coffee cart, holiday-light installation, storage units, a car wash...).

Structure:
1. HOOK (line 1, max 9 words): the most surprising true fact about it, with a number
   (pattern: "[thing] earns [amount] while you [do nothing]"; your own words). It is shown as
   big text on the first frame.
2. HOW IT MAKES MONEY (3-4 lines): what customers pay for and the basic math (price minus cost).
3. WHAT IT COSTS TO START (1-2 lines): a typical range, honestly ("usually $2,000 to $5,000").
4. THE CATCH (2-3 lines): the part beginners underestimate (location, time, licences,
   competition, maintenance). This is what makes the channel trustworthy.
5. LAST LINE: a direct question to the viewer ("Would you try this, or is it too much work?").
Never promise income; say figures vary a lot by city.

Length: 11-15 lines, 105-135 words in total (45-60 seconds spoken).""",

    "check": """Write ONE check Short: Ollie checks a belief about money, saving, debt, credit,
banks, salaries, taxes in general or starting a business that millions of people hold
({topic_line}). Renting vs buying, checking your credit score and buying in bulk were already
made: pick another belief (a 0% loan is free, a tax refund is a bonus, debit is safer than
credit online, you need a lot of money to start a business, a bigger raise always means more
take-home pay, extended warranties are worth it...). General facts only:
no personal financial, investment, legal or medical advice.

Structure:
1. HOOK (line 1, max 9 words): the surprising TRUTH as a statement with a number, not the
   belief and not a question (pattern: "That 0% loan can cost you $600."). It is shown as big
   text on the first frame.
2. STAKES (line 2): who loses money and why they never notice. No verdict yet.
3. VERDICT (line 3): the belief in one line and Ollie's verdict, with badge "FALSE", "TRUE"
   or "HALF TRUE".
4. WHY (3-5 lines): where the belief comes from and how it really works, with one concrete
   number or example.
5. WHAT TO DO (1-2 lines): a simple, safe, widely accepted tip.
6. LAST LINE: a direct question to the viewer about their own habit.

Length: 9-12 lines, 80-105 words in total (35-45 seconds spoken).""",
}

LIMITS = {  # format: (min lines, max lines, min words, max words)
    "story": (11, 17, 100, 150),
    "race": (11, 19, 95, 150),
    "lesson": (9, 16, 85, 135),
    "idea": (10, 16, 95, 145),
    "check": (8, 13, 70, 115),
}

PROMPT = """{body}

{rules}
{examples_block}
Do NOT repeat or closely overlap any of these previous videos (topic and title). A new
video must differ in its money idea AND its hook: a new cast, setup or amount on the same idea
counts as a repeat.
{history}

Also never use these overused stories (other channels made them viral already): the red
paperclip traded for a house, Ronald Wayne selling his Apple stake, the McDonald brothers and
Ray Kroc, the Pet Rock, bubble wrap's invention, the man who sold the Eiffel Tower, Blockbuster
turning down Netflix.

Return ONLY JSON:
{{"topic": "...", "title": "...", "description": "...", "tags": ["..."],
  "lines": [{{"text": "...", "image": "...", "badge": "1997"}}, {{"text": "...", "image": "..."}}]}}"""

EDITOR = """You are a strict editor of viral YouTube Shorts. Make more viewers watch this to the
end and rewatch it: the first line is the strongest true fact (max 9 words, with a number), every
line adds something new, cut filler and repeated ideas, keep numbers concrete, the last line
lands fast. Remove anything you are not sure is true. Keep the same format, the same topic, the
same JSON shape with image/badge fields, and the length limits: {limits}. Do not add a sign-off.

Script:
{script}

Return ONLY the improved JSON."""


FACT_CHECK = """You are a strict fact-checker for a finance and business YouTube channel called
"Ollie Checks". Check every line of this script. For each claim (a number, a date, a name, a law,
a rule, a "must", a "always", a cause) ask: is this well documented and true in general?
- A claim that something is required by law, banned, or fined: keep it only if you are sure
  the law exists; otherwise rewrite it as a recommendation or practice ("most owners restripe
  every few years").
- A precise figure you cannot back: turn it into an honest range or "about", or remove it.
- A popular legend or unsourced quote: add "reportedly" or remove it.
- A worked example with its assumption stated ("at about 7% a year, $1,000 becomes about
  $3,870 in 20 years") is NOT a claim to remove: check the arithmetic, fix it if wrong, and keep
  the numbers and their badges. Numbers on screen are what makes these videos work.
- Never add new facts. Keep the line count, the hook's meaning, the JSON shape, the image and
  badge fields (fix a badge if its line changed), and the length limits: {limits}.

Script:
{script}

Return ONLY the corrected JSON."""


def _fact_check(client, models, s: dict, fmt: str, limits: str, past=None) -> dict:
    """A separate fact-check pass: wrong 'musts', invented laws and exact figures are the
    mistakes the previews showed. Keeps the draft if the checked version breaks the rules."""
    try:
        raw = _chat(client, models, [{"role": "system", "content": SYSTEM},
                                     {"role": "user", "content": FACT_CHECK.format(
                                         limits=limits, script=json.dumps(s, ensure_ascii=False))}])
        checked = _extract_json(re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL))
        if not _problems(checked, fmt, past):
            print("   fact-check pass: ok")
            return checked
        print("   fact-check pass changed the length too much: kept the edited draft")
    except Exception as e:
        print(f"   fact-check pass skipped: {type(e).__name__}")
    return s


def next_format(history: list[dict]) -> str:
    """Rotate race -> lesson -> idea -> story -> check, so the same structure never runs twice in
    a row. FORMAT_V2=race|lesson|idea|story|check forces one."""
    forced = os.getenv("FORMAT_V2", "").strip().lower()
    if forced in FORMATS:
        return forced
    for rec in reversed(history):
        if rec.get("kind") in FORMATS:
            return FORMATS[(FORMATS.index(rec["kind"]) + 1) % len(FORMATS)]
    return FORMATS[0]


_STOP = set("a an the of to in on for and or is are was were be been your you my his her their "
             "it its this that with at by from as how why what who one only just shorts".split())


def _tokens(text: str) -> list[str]:
    text = re.sub(r"#\w+", " ", str(text).lower())
    return [w for w in re.findall(r"[a-z0-9$%][a-z0-9$%,.']*", text)
            if w.strip(".,'") not in _STOP]


def too_similar(text: str, past: list[str]) -> str | None:
    """The earlier title/hook that `text` nearly repeats, or None. Near-identical videos
    ("Three friends got $1,000..." 4 times in 5 days) are what YouTube stops showing."""
    a = [w.strip(".,'") for w in _tokens(text)]
    if len(a) < 3:
        return None
    a_set, a_tri = set(a), {tuple(a[i:i + 3]) for i in range(len(a) - 2)}
    for old in past:
        b = [w.strip(".,'") for w in _tokens(old or "")]
        if len(b) < 3:
            continue
        b_set = set(b)
        if len(a_set & b_set) / len(a_set | b_set) >= 0.5:
            return old
        if a_tri & {tuple(b[i:i + 3]) for i in range(len(b) - 2)}:
            return old
    return None


_QUESTION_START = re.compile(r"^(does|do|did|is|are|can|could|should|would|will|why|what|how|"
                             r"you think|did you know|most people|have you)\b", re.I)
HOOK_STYLE = ("The hook (line 1) must be a statement with a number in it, not a question and "
              "not \"You think...\": state the surprising result.")
TITLE_STYLE = "The title must be a statement with a number or stake, not a yes/no question."
REPEAT = "Too close to an earlier video"


def _problems(s: dict, fmt: str, past: list[str] | None = None) -> list[str]:
    lo_l, hi_l, lo_w, hi_w = LIMITS[fmt]
    issues = []
    lines = s.get("lines") or []
    if not lo_l <= len(lines) <= hi_l:
        issues.append(f"Use {lo_l + 1}-{hi_l - 1} lines (you used {len(lines)}).")
    words = sum(len(str(l.get("text", "")).split()) for l in lines)
    if not lo_w <= words <= hi_w:
        issues.append(f"Use {lo_w + 10}-{hi_w - 10} words in total (you wrote {words}).")
    if any(not l.get("text") or not l.get("image") for l in lines):
        issues.append('Every line needs "text" and "image".')
    hook_max = 13 if fmt == "race" else 10
    if lines and len(str(lines[0].get("text", "")).split()) > hook_max:
        issues.append(HOOK_ISSUE)
    hook = str(lines[0].get("text", "")).strip() if lines else ""
    if hook and (hook.endswith("?") or _QUESTION_START.match(hook)
                 or not re.search(r"\d", hook)):
        issues.append(HOOK_STYLE)
    if any(len(str(l.get("text", "")).split()) > 18 for l in lines):
        issues.append("Every line must be at most 14 words.")
    if any(len(str(l.get("badge") or "")) > 24 for l in lines):
        issues.append("Badges must be at most 22 characters.")
    title = str(s.get("title") or "")
    if not title or len(title) > 70:
        issues.append("Title must be present and at most 55 characters.")
    if title.rstrip().endswith("?"):
        issues.append(TITLE_STYLE)
    if past:
        for text in (title, hook):
            old = too_similar(text, past)
            if old:
                issues.append(f'{REPEAT} ("{old}"). Choose a different money idea, cast and '
                              "hook, not a new version of that video.")
                break
    if fmt == "race":
        money_badges = sum(1 for l in lines if re.search(r"\d", str(l.get("badge") or "")))
        if money_badges < 4:
            issues.append("Show the race in numbers: at least 4 badges with digits "
                          '("YEAR 20: $3,870", "365 x $10 = $3,650").')
        if lines and "?" not in str(lines[-1].get("text", "")):
            issues.append('End with a question to the viewer ("Which one are you?").')
    last = str(lines[-1].get("text", "")).lower() if lines else ""
    if re.search(r"\b(subscribe|follow for|like and)\b", last):
        issues.append("Remove the sign-off from the last line.")
    return issues


HOOK_ISSUE = "The first line (hook) must be at most 9 words (12 in a race)."


def _soft_ok(s: dict, fmt: str, issues: list[str]) -> bool:
    """Publishable despite small problems (a slightly long hook or word count)."""
    lo_l, hi_l, lo_w, hi_w = LIMITS[fmt]
    words = sum(len(str(l.get("text", "")).split()) for l in s.get("lines") or [])
    for issue in issues:
        if issue in (HOOK_ISSUE, HOOK_STYLE, TITLE_STYLE) or issue.startswith(
                ("Show the race", "End with a question")):
            continue
        if issue.startswith("Use ") and "words" in issue and lo_w - 20 <= words <= hi_w + 25:
            continue
        return False
    return True


_DOLLARS = re.compile(r"(\d[\d.,]*)\s+(thousand|million|billion|trillion)\s+dollars", re.I)


def _digits(text: str) -> str:
    """'1.6 million dollars' -> '$1.6 million' (the hook is shown on screen; TTS reads both)."""
    return _DOLLARS.sub(lambda m: f"${m.group(1)} {m.group(2).lower()}", text)


def _to_script(s: dict, fmt: str) -> dict:
    scenes = []
    for l in s["lines"]:
        image = str(l["image"]).strip()
        sc = {"speaker": "narrator", "voice": "bm_george",   # Kokoro fallback = Ollie's voice
              "text": _digits(str(l["text"]).strip()), "image": image,
              "query": " ".join(re.findall(r"[a-zA-Z]+", image)[:3]) or "money"}
        if l.get("badge") and scenes:   # no badge on the hook: the big hook text is there
            sc["badge"] = str(l["badge"]).strip().upper()[:24]
        scenes.append(sc)
    title = str(s["title"]).strip()
    if not title.lower().endswith("#shorts"):
        title = title[:90] + " #Shorts"
    return {"topic": s["topic"], "title": title, "description": s.get("description", ""),
            "tags": s.get("tags", []), "scenes": scenes, "format": "narrated", "kind": fmt}


def write(cfg: Config, fmt: str, past_topics: list[str], forced_topic: str | None = None,
          examples: list[str] | None = None, past_titles: list[str] | None = None,
          past_hooks: list[str] | None = None) -> dict:
    client, model = _client(cfg)
    models = [model] + [m for m in FALLBACK_MODELS.get(cfg.llm_provider, []) if m != model]
    titles = [re.sub(r"\s*#shorts\s*$", "", t or "", flags=re.I) for t in (past_titles or [])]
    titles += [""] * (len(past_topics) - len(titles))
    history = "\n".join(f"- {t}" + (f' / "{ti}"' if ti else "")
                        for t, ti in list(zip(past_topics, titles))[-120:]) or "- (none yet)"
    # titles and hooks of the last ~6 weeks must not be repeated (topics are in the prompt)
    past = [t for t in titles[-90:] if t] + [h for h in (past_hooks or [])[-90:] if h]
    if forced_topic:
        past = []
    topic_line = (f"the topic is: {forced_topic}" if forced_topic
                  else "choose the topic yourself")
    examples_block = ""
    if examples and not forced_topic:
        examples_block = ("\nShorts in this niche that got many views. Learn only WHY they work "
                          "(hook, number, pace); never retell the same story or copy titles:\n"
                          + "\n".join(f"- {e}" for e in examples) + "\n")
    body = PROMPTS[fmt].format(topic_line=topic_line)
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": PROMPT.format(body=body, rules=COMMON_RULES,
                                                          examples_block=examples_block,
                                                          history=history)}]
    lo_l, hi_l, lo_w, hi_w = LIMITS[fmt]
    limits = f"{lo_l + 1}-{hi_l - 1} lines, {lo_w + 10}-{hi_w - 10} words"
    best = None
    for attempt in range(5):
        raw = re.sub(r"<think>.*?</think>", "", _chat(client, models, messages), flags=re.DOTALL)
        try:
            s = _extract_json(raw)
            issues = _problems(s, fmt, past)
        except (ValueError, json.JSONDecodeError) as e:
            s, issues = None, [f"Invalid JSON: {e}"]
        if s is not None and issues and _soft_ok(s, fmt, issues):
            if best is None or len(issues) < len(best[1]):
                best = (s, issues)
        if not issues:
            try:
                raw2 = _chat(client, models, [{"role": "system", "content": SYSTEM},
                                              {"role": "user", "content": EDITOR.format(
                                                  limits=limits,
                                                  script=json.dumps(s, ensure_ascii=False))}])
                edited = _extract_json(re.sub(r"<think>.*?</think>", "", raw2, flags=re.DOTALL))
                if not _problems(edited, fmt, past):
                    s = edited
                    print("   editor pass: ok")
            except Exception as e:
                print(f"   editor pass skipped: {type(e).__name__}")
            return _to_script(_fact_check(client, models, s, fmt, limits, past), fmt)
        print(f"  ↻ {fmt} revision {attempt + 1}: {' '.join(issues)}")
        messages += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": "Fix these problems and return the full JSON "
                                                 "again: " + " ".join(issues)}]
    if best is not None:
        print(f"  ✓ using the best {fmt} script so far despite: {' '.join(best[1])}")
        return _to_script(_fact_check(client, models, best[0], fmt, limits, past), fmt)
    raise RuntimeError(f"Could not get a valid {fmt} script after 5 attempts")
