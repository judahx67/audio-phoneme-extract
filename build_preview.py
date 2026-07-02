"""Render a timing-check video: each syllable's word pops over black as it
is sung, with the syllable index and phones underneath. Watch it to verify
alignment before preparing images.

Usage:
    python build_preview.py --syllables syllables.json --audio song.wav --output preview.mp4
"""
import argparse
import json
import subprocess

ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Syl,Arial,72,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,3,0,5,10,10,10,1
Style: Idx,Arial,28,&H00A0A0A0,&H00A0A0A0,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,5,10,10,10,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def ts(t):
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def audio_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


def write_ass(syllables, path, audio_end):
    pop = r"{\an5\pos(640,340)\fscx40\fscy40\t(0,70,\fscx100\fscy100)}"
    with open(path, "w", encoding="utf-8") as f:
        f.write(ASS_HEADER)
        for i, syl in enumerate(syllables):
            start = syl["start"]
            end = syllables[i + 1]["start"] if i + 1 < len(syllables) else audio_end
            main = syl.get("word") or syl["text"]
            f.write(f"Dialogue: 0,{ts(start)},{ts(end)},Syl,,0,0,0,,{pop}{main}\n")
            f.write(f"Dialogue: 0,{ts(start)},{ts(end)},Idx,,0,0,0,,"
                    f"{{\\an5\\pos(640,430)}}#{i + 1}  {syl['text']}\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--syllables", required=True)
    parser.add_argument("--audio", required=True)
    parser.add_argument("--output", default="preview.mp4")
    args = parser.parse_args()

    with open(args.syllables, encoding="utf-8") as f:
        syllables = json.load(f)
    duration = audio_duration(args.audio)

    ass_path = args.output + ".ass"
    write_ass(syllables, ass_path, duration)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error",
         "-f", "lavfi", "-i", f"color=c=black:s=1280x720:r=30:d={duration:.2f}",
         "-i", args.audio,
         "-vf", f"ass={ass_path}",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
         "-c:a", "aac", "-shortest", args.output],
        check=True,
    )
    print(f"{len(syllables)} syllables -> {args.output}")


if __name__ == "__main__":
    main()
