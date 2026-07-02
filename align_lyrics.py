"""
Force-align known lyrics to a song's audio, producing word-level timestamps.

Uses WhisperX's wav2vec2-based forced alignment directly against YOUR
lyrics text (not Whisper's own guess at the words) — this is much more
reliable than plain ASR for singing, since Whisper frequently mishears
sung lyrics.

Install:
    pip install whisperx

Usage:
    python align_lyrics.py --audio song.mp3 --lyrics lyrics.txt --output word_alignment.json

lyrics.txt should just be the plain lyrics, one line per line of the song.
"""
import argparse
import json

import whisperx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio", required=True)
    parser.add_argument("--lyrics", required=True, help="Plain text file with the song's lyrics")
    parser.add_argument("--output", default="word_alignment.json")
    parser.add_argument("--language", default="en")
    parser.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    args = parser.parse_args()

    with open(args.lyrics, "r", encoding="utf-8") as f:
        lyrics_text = " ".join(line.strip() for line in f if line.strip())

    audio = whisperx.load_audio(args.audio)
    duration = len(audio) / 16000  # whisperx loads audio at 16kHz

    # Treat the whole song as a single segment so wav2vec2 forced-aligns
    # your known lyrics against the full audio, rather than relying on
    # Whisper's own segment boundaries.
    segments = [{"text": lyrics_text, "start": 0.0, "end": duration}]

    model_a, metadata = whisperx.load_align_model(language_code=args.language, device=args.device)
    result = whisperx.align(segments, model_a, metadata, audio, args.device, return_char_alignments=False)

    words = []
    for seg in result["segments"]:
        for w in seg.get("words", []):
            words.append({
                "word": w.get("word", ""),
                "start": w.get("start"),
                "end": w.get("end"),
            })

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(words, f, indent=2)

    aligned = sum(1 for w in words if w["start"] is not None)
    print(f"Aligned {aligned}/{len(words)} words -> {args.output}")


if __name__ == "__main__":
    main()
