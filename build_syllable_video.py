"""
Build a "one image per syllable" video from:
  - a folder of images (used in sorted filename order)
  - a word-level timestamp JSON (from align_lyrics.py)
  - the original song audio

Install:
    pip install pyphen
    (also requires ffmpeg + ffprobe on your PATH)

Usage:
    python build_syllable_video.py \
        --align-json word_alignment.json \
        --images-dir ./images \
        --audio song.mp3 \
        --output final.mp4
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

def load_words(align_json_path):
    with open(align_json_path, "r", encoding="utf-8") as f:
        words = json.load(f)

    # Fill in any missing timestamps by interpolating between the nearest
    # words that DO have timing (the aligner sometimes drops timing for
    # punctuation-heavy or out-of-dictionary tokens).
    n = len(words)
    for i, w in enumerate(words):
        if w.get("start") is not None and w.get("end") is not None:
            continue
        prev_end = next(
            (words[j]["end"] for j in range(i - 1, -1, -1) if words[j].get("end") is not None),
            0.0,
        )
        next_start = next(
            (words[j]["start"] for j in range(i + 1, n) if words[j].get("start") is not None),
            prev_end + 0.3,
        )
        w["start"], w["end"] = prev_end, next_start
    return words


def syllabify_word(word, dic):
    clean = re.sub(r"[^\w'-]", "", word)
    if not clean:
        return [word] if word else []
    parts = dic.inserted(clean).split("-")
    return parts if parts else [clean]


def build_syllables(words, language="en_US"):
    try:
        import pyphen
    except ImportError:
        sys.exit("Missing dependency. Run: pip install pyphen")
    dic = pyphen.Pyphen(lang=language)
    syllables = []  # list of dicts: {"text", "start", "end"}
    for w in words:
        parts = syllabify_word(w["word"], dic)
        if not parts:
            continue
        span = w["end"] - w["start"]
        step = span / len(parts)
        for i, part in enumerate(parts):
            s = w["start"] + i * step
            e = w["start"] + (i + 1) * step
            syllables.append({"text": part, "start": s, "end": e})
    return syllables


def get_audio_duration(audio_path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", audio_path],
        capture_output=True, text=True, check=True,
    )
    return float(result.stdout.strip())


def build_edl(syllables, images, total_duration):
    """Pair syllables 1:1 with images in order; each image holds the
    screen from its syllable's start until the next syllable begins
    (so instrumental gaps just extend the previous image)."""
    n_syl, n_img = len(syllables), len(images)
    if n_syl != n_img:
        print(f"WARNING: {n_syl} syllables vs {n_img} images -- counts don't match.")
        if n_img < n_syl:
            print("  Looping images to cover the extra syllables.")
        else:
            print(f"  Ignoring the last {n_img - n_syl} unused images.")

    edl = []
    for i, syl in enumerate(syllables):
        img = images[i % n_img] if n_img < n_syl else images[i]
        start = syl["start"] if i > 0 else 0.0
        end = syllables[i + 1]["start"] if i + 1 < n_syl else total_duration
        duration = max(end - start, 0.04)  # floor to avoid zero/negative durations
        edl.append((img, start, duration))
    return edl


def write_concat_file(edl, path):
    with open(path, "w", encoding="utf-8") as f:
        for img, _, duration in edl:
            f.write(f"file '{os.path.abspath(img)}'\n")
            f.write(f"duration {duration:.4f}\n")
        # ffmpeg's concat demuxer needs the final image repeated --
        # its stated duration on the line above is otherwise ignored.
        if edl:
            f.write(f"file '{os.path.abspath(edl[-1][0])}'\n")


def render_video(concat_path, audio_path, output_path, width=1920, height=1080, fps=30):
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,format=yuv420p"
    )
    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", concat_path,
        "-i", audio_path,
        "-vf", vf, "-r", str(fps),
        "-c:v", "libx264", "-c:a", "aac",
        "-shortest",
        output_path,
    ]
    subprocess.run(cmd, check=True)


def main():
    parser = argparse.ArgumentParser()
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--align-json", help="whisperx word-level JSON; syllables built via pyphen")
    src.add_argument("--syllables-json", help="pre-built syllable JSON, e.g. from mfa_textgrid_to_syllables.py")
    parser.add_argument("--images-dir", required=True)
    parser.add_argument("--audio", required=True)
    parser.add_argument("--output", default="output.mp4")
    parser.add_argument("--language", default="en_US", help="pyphen language code (only used with --align-json)")
    parser.add_argument("--fps", type=int, default=30)
    args = parser.parse_args()

    if args.syllables_json:
        with open(args.syllables_json, "r", encoding="utf-8") as f:
            syllables = json.load(f)
    else:
        words = load_words(args.align_json)
        syllables = build_syllables(words, args.language)

    images = sorted(
        str(p) for p in Path(args.images_dir).iterdir()
        if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
    )
    if not images:
        sys.exit(f"No images found in {args.images_dir}")

    duration = get_audio_duration(args.audio)
    edl = build_edl(syllables, images, duration)

    concat_path = "concat_list.txt"
    write_concat_file(edl, concat_path)
    render_video(concat_path, args.audio, args.output, fps=args.fps)
    print(f"Done -> {args.output}  ({len(syllables)} syllables, {len(images)} images)")


if __name__ == "__main__":
    main()
