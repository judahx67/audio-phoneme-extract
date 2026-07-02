# Syllable-to-video

One image per sung syllable, timed by forced alignment (MFA).

## Requirements

- ffmpeg/ffprobe on PATH
- conda env `aligner` containing montreal-forced-aligner, demucs, and textgrid.
- MFA models (once): `mfa model download acoustic english_us_arpa` and the same
  for `dictionary`. Run mfa inside the env (`conda run -n aligner mfa ...`).

## Inputs

- The song as wav.
- `lyrics.txt`: the lyrics typed by hand, one line per sung line. Need to match EXACTLY, no need for timecodes
- `images/`: one image per syllable, used in sorted filename order

## Pipeline

```bash
# 1. Isolate vocals. Aligning the full mix fails or lands words late.
python -m demucs --two-stems=vocals -d cpu -o separated song.wav

# 2. Corpus folder: audio + transcript sharing a basename.
mkdir corpus
cp separated/htdemucs/song/vocals.wav corpus/song.wav
cp lyrics.txt corpus/song.lab

# 3. Align. mfa_config.yaml raises the beam; the default (10) fails on singing.
mfa align --clean -c mfa_config.yaml corpus english_us_arpa english_us_arpa mfa_output

# 4. Syllable timestamps. --min-duration folds syllables that would flash
#    by in under 100ms into their neighbor. Prints the image count you need.
python mfa_textgrid_to_syllables.py --textgrid mfa_output/song.TextGrid \
    --output syllables.json --min-duration 0.10

# 5. Timing check before making images: each word pops over black as sung.
python build_preview.py --syllables syllables.json --audio song.wav --output preview.mp4

# 6. Final render.
python build_syllable_video.py --syllables-json syllables.json \
    --images-dir images --audio song.wav --output final.mp4
```

Each image stays up from its syllable's start until the next syllable starts,
so instrumental gaps extend whatever image is showing.

`align_lyrics.py` is an unused whisperx-based fallback aligner; the MFA path
above works, so you can ignore it.
