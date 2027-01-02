"""YouTube Shorts AI agent: topic -> script -> voice -> footage -> montage -> upload.

Usage:
  python main.py --auth                 # one-time YouTube login
  python main.py                        # make one Short and publish it
  python main.py --no-upload            # make the video only (test run)
  python main.py --topic "Ship of Theseus"
  python main.py --count 2              # several Shorts in one run
"""
import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from shorts_agent.captions import build_ass
from shorts_agent.config import Config
from shorts_agent.motion import MIN_SHOW
from shorts_agent.render import add_badge, add_plate, add_speaker, assemble, make_scene_clip
from shorts_agent.visuals import fetch_clip
from shorts_agent.voice import narrate_scene


def load_history(cfg: Config) -> list[dict]:
    if cfg.history_file.exists():
        return json.loads(cfg.history_file.read_text())
    return []


def reserved_topics(cfg: Config) -> list[str]:
    """Topics of the films made by hand (3D) and published outside this workflow:
    they are not in the history, so without this list an episode could repeat them."""
    f = cfg.history_file.parent / "reserved_topics.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def save_history(cfg: Config, history: list[dict]):
    cfg.history_file.parent.mkdir(parents=True, exist_ok=True)
    cfg.history_file.write_text(json.dumps(history, indent=2, ensure_ascii=False))


def youtube_ready(cfg: Config) -> bool:
    return bool(os.getenv("YT_TOKEN_JSON") or os.getenv("YT_REFRESH_TOKEN")
                or cfg.token_file.exists())


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50] or "short"


WINTER_LOOK = ("Winter: snow on the ground and snowflakes in the air outdoors, snow behind the windows "
               "indoors, other people in warm coats, scarves and hats, frosty breath, cold blue winter light")


def make_short(cfg: Config, script: dict, upload: bool, style: str, category: str,
               extra: dict | None = None) -> dict:
    """Voice + visuals + montage (+ upload) for a ready script."""
    print(f"   Topic: {script['topic']}\n   Title: {script['title']}")
    cfg.category_id = category

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    workdir = (Path(os.environ["RESUME_DIR"]) if os.getenv("RESUME_DIR")  # finish a stopped run
               else cfg.output_dir / f"{stamp}-{slugify(script['topic'])}")
    workdir.mkdir(parents=True, exist_ok=True)
    from shorts_agent import winter_fx
    winter = winter_fx.active()
    if winter:                           # January 2027: every picture in winter (season.json)
        for sc in script.get("scenes", []):
            if sc.get("image") and "winter" not in sc["image"].lower():
                sc["image"] = sc["image"].rstrip(". ") + (". " + WINTER_LOOK)
    (workdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False))

    # 2. Voice for every scene (one voice for the whole video)
    from shorts_agent import voice as tts
    tts.engines_used.clear()
    from shorts_agent.dialogue import CHARACTERS, EDGE_VOICES
    film = script.get("format") == "film"
    dialogue = script.get("format") == "dialogue" or film
    narrated = script.get("format") == "narrated"

    def voice_all():
        # Ollie & Buddy episodes carry their own voice, speed and pitch per line (duo.VOICES)
        return [narrate_scene(sc["text"],
                              sc.get("edge") or EDGE_VOICES.get(sc.get("speaker"), cfg.voice),
                              sc.get("rate") or cfg.voice_rate, workdir, i,
                              sc.get("voice") or (CHARACTERS[sc["speaker"]][1]
                                                  if sc.get("speaker") in CHARACTERS else None),
                              pitch=sc.get("pitch"))
                for i, sc in enumerate(script["scenes"])]
    def voice_turns():
        """Ollie & Buddy: each run of lines by one speaker is read in ONE Edge call, the way the
        What If narrator reads a chapter (user, 12-29: "the voice like the What If agent").
        Line by line restarted the intonation on every sentence. None if Edge fails."""
        from shorts_agent.voice import narrate_script
        out, scenes, i = [], script["scenes"], 0
        while i < len(scenes):
            j = i
            while j + 1 < len(scenes) and scenes[j + 1].get("speaker") == scenes[i].get("speaker"):
                j += 1
            sc = scenes[i]
            part = narrate_script([x["text"] for x in scenes[i:j + 1]], sc.get("edge") or cfg.voice,
                                  sc.get("rate") or cfg.voice_rate, workdir, start_index=i,
                                  tries=8, tag=f"turn{i}", pad_last=True,
                                  pitch=sc.get("pitch") or "+0Hz")
            if part is None:
                print("   (a turn could not be voiced in one pass: voicing line by line)")
                return None
            out += part
            i = j + 1
        return out
    narration = None
    if script.get("format") == "narrated":          # one narrator: read the script in one pass
        from shorts_agent.voice import narrate_script
        narration = narrate_script([sc["text"] for sc in script["scenes"]],
                                   EDGE_VOICES.get("narrator", cfg.voice),
                                   os.getenv("NARRATOR_RATE", "+5%"), workdir)
    if narration is None and script.get("kind") == "duo":
        narration = voice_turns()
    if narration is None:
        narration = voice_all()
    if len(tts.engines_used) > 1:
        print("   re-voicing all scenes so the whole video has the same voice")
        narration = voice_all()

    # 3. Footage per scene
    clips, wavs, all_words, t0, used = [], [], [], 0.0, set()
    carried = None                                     # a fact card that goes on in the next scene
    from shorts_agent import aiart, anymodel, openrouter_video, pollinations_video
    cartoon = style == "cartoon"
    use_any = anymodel.enabled() and cartoon          # free AI pictures via AnyModel
    animator = None                                    # paid image-to-video, if a key is set
    if cartoon:
        animator = pick_animator(anymodel, openrouter_video, pollinations_video, use_any)
    if animator:
        print(f"   Animation: {animator.describe()}"
              if animator.on else "   Animation: off (AI pictures with camera motion)")
    art_on, art_fails, seed = [aiart.enabled()], [0], aiart.new_seed()
    for i, (scene, (wav, dur, words)) in enumerate(zip(script["scenes"], narration)):
        print(f"🎞  Scene {i + 1}/{len(script['scenes'])}: {scene['query']}")
        duo = script.get("kind") == "duo"     # who speaks shows in the caption colour
        colour = (CHARACTERS[scene["speaker"]][2]
                  if scene.get("speaker") in CHARACTERS and (duo or not film) else None)
        all_words += [[s + t0, e + t0, w] + ([colour] if colour else []) for s, e, w in words]
        src = None
        pic = workdir / f"ai_{i}.jpg"
        desc = scene.get("image") or f"{scene['query']}, illustrating: {scene['text']}"
        if pic.exists():                                   # resumed run
            src = pic
        elif film and scene.get("cast") and art_on[0] and cartoon:
            if aiart.draw_cast(desc, scene["cast"], pic, seed):   # Buddy / Ollie in the shot
                src = pic
        elif use_any and anymodel.draw(desc, pic):
            src = pic
        if not src and art_on[0] and cartoon:
            if pic.exists() or aiart.draw(desc, pic, seed):
                src, art_fails[0] = pic, 0
            else:
                art_fails[0] += 1
                if art_fails[0] >= 2:
                    print("   AI art is not answering: Pixabay for the rest of this video")
                    art_on[0] = False
        anim = workdir / f"anim_{i}.mp4"
        if src == pic and (anim.exists() or (animator and animator.on and animator.animate(
                pic, scene.get("motion") or desc, dur, anim))):
            src = anim
        if not src:
            src = fetch_clip(scene["query"], cfg.pexels_api_key, workdir, i, used, dur,
                             style=style)
        if not src:
            print("   (no visual found, using gradient background)")
        clip = workdir / f"scene_{i}.mp4"
        if film:                       # characters act inside the pictures: no stickers
            base = workdir / f"scene_{i}_bg.mp4"
            make_scene_clip(cfg, src, dur, base)
            if scene.get("plate"):
                add_plate(cfg, base, scene["plate"], clip)
                # a card on a very short line ("Look.") was gone after 0.9 s: it stays on
                # screen into the next scene until it can be read
                carried = (scene["plate"], dur) if dur < MIN_SHOW - 0.6 else None
            elif carried:
                add_plate(cfg, base, carried[0], clip, start=carried[1],
                          end=min(MIN_SHOW, carried[1] + dur))
                carried = None
            else:
                base.replace(clip)
        elif narrated:                 # format v2: one narrator, no character stickers
            base = workdir / f"scene_{i}_bg.mp4"
            make_scene_clip(cfg, src, dur, base)
            if scene.get("badge"):
                add_badge(cfg, base, scene["badge"], clip)
            else:
                base.replace(clip)
        elif scene.get("speaker") in CHARACTERS:
            base = workdir / f"scene_{i}_bg.mp4"
            make_scene_clip(cfg, src, dur, base)
            if scene.get("badge"):
                badged = workdir / f"scene_{i}_badge.mp4"
                add_badge(cfg, base, scene["badge"], badged)
                base = badged
            # story episodes: no Buddy/Ollie stickers over the story and its animation (user, 12-15);
            # the character card appears only on the closing line
            if script.get("kind") == "story" and i < len(script["scenes"]) - 1:
                base.replace(clip)
            else:
                add_speaker(cfg, base, scene["speaker"], clip)
        else:
            make_scene_clip(cfg, src, dur, clip)
        clips.append(clip)
        wavs.append(wav)
        t0 += dur

    # 4. Captions + montage
    print("🎬 Rendering…")
    ass = workdir / "subs.ass"
    ass.write_text(build_ass(all_words, cfg.width, cfg.height, cfg.font,
                             hook=script["scenes"][0]["text"] if script.get("scenes") else None,
                             dialogue=dialogue, film=film,
                             title_card=script.get("name") if script.get("kind") == "duo" else None),
              encoding="utf-8")
    final = workdir / "final.mp4"
    sfx = None
    if narrated:
        from shorts_agent import sfx as sfx_mod
        if sfx_mod.enabled():
            starts, t1 = [], 0.0
            for sc, (_, d, _) in zip(script["scenes"], narration):
                if sc.get("badge"):
                    starts.append(t1 + 0.15)            # the badge fades in at the scene start
                t1 += d
            events = [(s, "pop") for s in starts[:-1]] + [(s, "ding") for s in starts[-1:]]
            if events:
                sfx = sfx_mod.track(t0, events, workdir / "sfx.wav")
    assemble(cfg, workdir, clips, wavs, ass, final, badge=not (dialogue or narrated), sfx=sfx,
             duo=script.get("kind") == "duo")
    if winter:                           # falling snow, frosty edge, colder colours
        winter_file = workdir / "final_winter.mp4"
        if winter_fx.apply(str(final), str(winter_file)) == str(winter_file):
            final.rename(workdir / "final_plain.mp4")
            winter_file.rename(final)          # final.mp4 stays the file that is uploaded
    print(f"   ✓ {final}  ({t0:.1f} s)")

    record = {"topic": script["topic"], "title": script["title"],
              "created": datetime.now(timezone.utc).isoformat(), "file": str(final),
              "video_id": None, "kind": script.get("kind", "myth"),
              "hook": script["scenes"][0]["text"] if script.get("scenes") else "",
              **(extra or {})}

    # 5. Upload
    if upload:
        from shorts_agent.youtube import upload as yt_upload
        print(f"📤 Uploading to YouTube ({cfg.privacy_status})…")
        vid = yt_upload(cfg, final, script)
        record["video_id"] = vid
        print(f"   ✓ https://youtube.com/shorts/{vid}")
    return record



class _Chain:
    """Animate with the cheapest service; if it runs out or fails, the next one takes over
    for the scenes the first one would still have animated."""

    def __init__(self, first, backup):
        self.first, self.backup, self.count = first, backup, 0
        if backup is not None and hasattr(backup, "every"):
            backup.every = 1          # the first animator's schedule decides which scenes

    @property
    def on(self):
        return self.first.on or bool(self.backup and self.backup.on)

    def describe(self):
        d = self.first.describe() if self.first.on else "pictures"
        return d + (f"; backup {self.backup.model}" if self.backup and self.backup.on else "")

    def animate(self, pic, action, dur, out):
        index, self.count = self.count, self.count + 1
        if self.first.on:
            self.first.count = index
            if self.first.animate(pic, action, dur, out):
                return True
            if self.first.on or not self.first.wants(index):
                return False
        if self.backup and self.backup.on and self.first.wants(index):
            return self.backup.animate(pic, action, dur, out)
        return False


def pick_animator(anymodel, openrouter_video, pollinations_video, use_any):
    """VIDEO_ANIMATOR=pollinations|openrouter|anymodel|off; default: Pollinations (cheapest,
    ~1 cent/s) with OpenRouter as backup when both keys are set."""
    choice = os.getenv("VIDEO_ANIMATOR", "auto").strip().lower()
    if choice in ("0", "off", "none"):
        return None
    poll = pollinations_video.Animator() if pollinations_video.enabled() else None
    orr = (openrouter_video.Animator() if openrouter_video.enabled()
           and choice != "pollinations" else None)
    if choice == "openrouter" and orr:
        return orr
    if choice == "pollinations":          # Pollinations only, no paid backup
        return poll
    if choice == "anymodel" and use_any:
        return anymodel.Animator()
    if poll and poll.on:
        return _Chain(poll, orr if orr and orr.on else None)
    if orr:
        return orr
    return anymodel.Animator() if use_any else None

def wants_story(history: list[dict]) -> bool:
    """Alternate: a true money story, then a myth-check episode, then a story..."""
    mode = os.getenv("STORY_FORMAT", "alternate").strip().lower()
    if mode in ("always", "only"):
        return True
    if mode in ("0", "off", "never"):
        return False
    return (history[-1].get("kind") != "story") if history else True


def regular_script(cfg: Config, history: list[dict], topic: str | None, kind: str = ""):
    if os.getenv("VIDEO_FORMAT", "duo") == "duo":
        from shorts_agent.duo import write_duo
        print("✍  Writing an Ollie & Buddy episode with AI… (2 a week, ~2 minutes)")
        script = write_duo(cfg, [h["topic"] for h in history] + reserved_topics(cfg), topic,
                           past_titles=[h.get("title", "") for h in history])
        return script, "cartoon", "27", {"rubric": "duo"}
    if os.getenv("VIDEO_FORMAT", "duo") == "v2":
        from shorts_agent import formats
        from shorts_agent.trends import viral_examples
        fmt = kind if kind in formats.FORMATS else formats.next_format(history)
        examples = [] if topic else viral_examples("stories" if fmt == "story" else "money")
        print(f"✍  Writing a {fmt} Short with AI… (format v2, one narrator)")
        script = formats.write(cfg, fmt, [h["topic"] for h in history], topic, examples=examples,
                               past_titles=[h.get("title", "") for h in history],
                               past_hooks=[h.get("hook", "") for h in history])
        return script, "cartoon", "27", {"rubric": fmt}
    if os.getenv("VIDEO_FORMAT", "dialogue") == "film":
        from shorts_agent.film import write_film
        print("✍  Writing a cartoon film episode with AI… (Buddy gets tricked, Ollie checks)")
        script = write_film(cfg, [h["topic"] for h in history], topic)
        return script, "cartoon", "27", {"rubric": "film"}
    if (kind == "story" or (kind != "myth" and wants_story(history))) \
            and os.getenv("VIDEO_FORMAT", "dialogue") == "dialogue":
        from shorts_agent.story import write_story
        from shorts_agent.trends import viral_examples
        examples = [] if topic else viral_examples("stories")
        print("✍  Writing a true money story with AI… (Ollie tells, Buddy reacts)")
        script = write_story(cfg, [h["topic"] for h in history], topic, examples=examples)
        return script, "cartoon", "27", {"rubric": "stories"}
    from shorts_agent.plan import pick_rubric
    from shorts_agent.writer import write_script
    name, niche, style, category = pick_rubric(history)
    if os.getenv("CHANNEL_NICHE"):  # a niche set by hand wins over the rotation
        name, niche, style, category = "custom", cfg.niche, cfg.visual_style, cfg.category_id
    from shorts_agent.trends import viral_examples
    examples = [] if topic else viral_examples(name)
    if examples:
        print(f"   proven ideas: {len(examples)} viral Shorts, e.g. {examples[0]}")
    print(f"✍  Writing script with AI… (rubric: {name})")
    if os.getenv("VIDEO_FORMAT", "dialogue") == "dialogue":
        from shorts_agent.dialogue import write_dialogue
        script = write_dialogue(cfg, [h["topic"] for h in history], topic, niche=niche,
                                examples=examples)
    else:
        script = write_script(cfg, [h["topic"] for h in history], topic, niche=niche,
                              visual_style=style, examples=examples)
    return script, style, category, {"rubric": name}


def next_story_part(cfg: Config, history: list[dict], force_new: bool):
    """Return (script, part_no, series) for today's story, or None if today's 3 parts are done."""
    from shorts_agent import plan
    from shorts_agent.writer import write_series
    series = plan.load_series()
    if force_new or not series or series.get("date") != plan.today():
        print("✍  Writing a new 3-part cartoon story…")
        past = [h["series"] for h in history if h.get("series")]
        series = write_series(cfg, sorted(set(past)))
        series.update(date=plan.today(), done=0)
        print(f"   Story: {series['series_title']}")
    if series["done"] >= 3:
        return None
    n = series["done"]
    return series["parts"][n], n + 1, series


def main():
    p = argparse.ArgumentParser(description="YouTube Shorts AI agent")
    p.add_argument("--auth", action="store_true", help="one-time YouTube authorization")
    p.add_argument("--no-upload", action="store_true", help="render only, do not upload")
    p.add_argument("--topic", help="force a topic instead of letting the agent choose")
    p.add_argument("--script-file", help="use a ready script.json (skips the AI step)")
    p.add_argument("--count", type=int, default=1, help="how many Shorts to make")
    p.add_argument("--kind", choices=["", "story", "myth", "lesson", "idea", "check"], default=os.getenv("KIND", "").strip(),
                   help="force a true money story or a myth-check episode (default: alternate)")
    p.add_argument("--mode", choices=["auto", "normal", "story", "storyday", "slot"],
                   default=(os.getenv("MODE") or "auto").strip().lower(),
                   help="auto: a story every few days, otherwise a rotating rubric; "
                        "storyday: next story part only on story days, else nothing; "
                        "slot: whatever is due now by the daily plan (see shorts_agent/slots.py)")
    args = p.parse_args()
    cfg = Config()

    if args.auth:
        from shorts_agent.youtube import authorize_interactive
        authorize_interactive(cfg)
        return

    upload = not args.no_upload
    if upload and not youtube_ready(cfg):
        print("⚠  YouTube is not connected yet: the video will be made but not uploaded.")
        upload = False

    history = load_history(cfg)
    from shorts_agent.goal import goal_reached
    if upload and goal_reached(history):
        print("🎉 Subscriber goal reached: no new video. Set SUBSCRIBER_GOAL=0 to keep publishing.")
        return

    from shorts_agent import plan
    if args.script_file:
        script = json.loads(Path(args.script_file).read_text())
        record = make_short(cfg, script, upload, cfg.visual_style, cfg.category_id)
        history.append(record)
        save_history(cfg, history)
        return

    if args.mode == "slot":
        from shorts_agent.slots import decide
        due = decide(history, plan.load_series())
        print(f"🕒 Due now: {due}")
        if due == "none":
            return
        args.mode = "storyday" if due == "story" else "normal"
    if args.mode == "storyday" and not plan.is_story_day():
        print("Not a story day: nothing to publish in this slot.")
        return
    story = (args.mode in ("story", "storyday") or
             (args.mode == "auto" and not args.topic and plan.is_story_day()))
    if story and not upload:
        # Preview of a story: make all 3 parts at once, keep nothing.
        part = next_story_part(cfg, history, force_new=True)
        series = part[2]
        for n, script in enumerate(series["parts"], 1):
            print(f"\n=== Story part {n}/3 ===")
            make_short(cfg, script, False, "cartoon", plan.STORY_CATEGORY)
        return

    for n in range(args.count):
        if args.count > 1:
            print(f"\n=== Short {n + 1}/{args.count} ===")
        part = next_story_part(cfg, history, force_new=args.mode == "story") if story else None
        if part:
            script, part_no, series = part
            print(f"📖 Story day: part {part_no}/3 of \"{series['series_title']}\"")
            record = make_short(cfg, script, upload, "cartoon", plan.STORY_CATEGORY,
                                {"series": series["series_title"], "part": part_no})
            series["done"] = part_no
            plan.save_series(series)
            story = False if args.mode == "story" else story
        else:
            script, style, category, extra = regular_script(cfg, history,
                                                            args.topic if n == 0 else None,
                                                            kind=args.kind)
            record = make_short(cfg, script, upload, style, category, extra)
        history.append(record)
        save_history(cfg, history)


if __name__ == "__main__":
    main()
