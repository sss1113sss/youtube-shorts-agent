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
from shorts_agent.render import assemble, make_scene_clip
from shorts_agent.visuals import fetch_clip
from shorts_agent.voice import narrate_scene


def load_history(cfg: Config) -> list[dict]:
    if cfg.history_file.exists():
        return json.loads(cfg.history_file.read_text())
    return []


def save_history(cfg: Config, history: list[dict]):
    cfg.history_file.parent.mkdir(parents=True, exist_ok=True)
    cfg.history_file.write_text(json.dumps(history, indent=2, ensure_ascii=False))


def youtube_ready(cfg: Config) -> bool:
    return bool(os.getenv("YT_TOKEN_JSON") or os.getenv("YT_REFRESH_TOKEN")
                or cfg.token_file.exists())


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50] or "short"


def make_short(cfg: Config, history: list[dict], topic: str | None, script_file: str | None,
               upload: bool) -> dict:
    # 1. Script
    if script_file:
        script = json.loads(Path(script_file).read_text())
    else:
        from shorts_agent.writer import write_script
        print("✍  Writing script with AI…")
        script = write_script(cfg, [h["topic"] for h in history], topic)
    print(f"   Topic: {script['topic']}\n   Title: {script['title']}")

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    workdir = cfg.output_dir / f"{stamp}-{slugify(script['topic'])}"
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False))

    # 2. Voice for every scene (one voice for the whole video)
    from shorts_agent import voice as tts
    tts.engines_used.clear()
    narration = [narrate_scene(sc["text"], cfg.voice, cfg.voice_rate, workdir, i)
                 for i, sc in enumerate(script["scenes"])]
    if len(tts.engines_used) > 1:
        print("   re-voicing all scenes so the whole video has the same voice")
        narration = [narrate_scene(sc["text"], cfg.voice, cfg.voice_rate, workdir, i)
                     for i, sc in enumerate(script["scenes"])]

    # 3. Footage per scene
    clips, wavs, all_words, t0, used = [], [], [], 0.0, set()
    for i, (scene, (wav, dur, words)) in enumerate(zip(script["scenes"], narration)):
        print(f"🎞  Scene {i + 1}/{len(script['scenes'])}: {scene['query']}")
        all_words += [[s + t0, e + t0, w] for s, e, w in words]
        src = fetch_clip(scene["query"], cfg.pexels_api_key, workdir, i, used, dur,
                         style=cfg.visual_style)
        if not src:
            print("   (no visual found, using gradient background)")
        clip = workdir / f"scene_{i}.mp4"
        make_scene_clip(cfg, src, dur, clip)
        clips.append(clip)
        wavs.append(wav)
        t0 += dur

    # 4. Captions + montage
    print("🎬 Rendering…")
    ass = workdir / "subs.ass"
    ass.write_text(build_ass(all_words, cfg.width, cfg.height, cfg.font), encoding="utf-8")
    final = workdir / "final.mp4"
    assemble(cfg, workdir, clips, wavs, ass, final)
    print(f"   ✓ {final}  ({t0:.1f} s)")

    record = {"topic": script["topic"], "title": script["title"],
              "created": datetime.now(timezone.utc).isoformat(), "file": str(final),
              "video_id": None}

    # 5. Upload
    if upload:
        from shorts_agent.youtube import upload as yt_upload
        print(f"📤 Uploading to YouTube ({cfg.privacy_status})…")
        vid = yt_upload(cfg, final, script)
        record["video_id"] = vid
        print(f"   ✓ https://youtube.com/shorts/{vid}")
    return record


def main():
    p = argparse.ArgumentParser(description="YouTube Shorts AI agent")
    p.add_argument("--auth", action="store_true", help="one-time YouTube authorization")
    p.add_argument("--no-upload", action="store_true", help="render only, do not upload")
    p.add_argument("--topic", help="force a topic instead of letting the agent choose")
    p.add_argument("--script-file", help="use a ready script.json (skips the AI step)")
    p.add_argument("--count", type=int, default=1, help="how many Shorts to make")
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

    for n in range(args.count):
        if args.count > 1:
            print(f"\n=== Short {n + 1}/{args.count} ===")
        record = make_short(cfg, history, args.topic if n == 0 else None,
                            args.script_file, upload=upload)
        history.append(record)
        save_history(cfg, history)


if __name__ == "__main__":
    main()
