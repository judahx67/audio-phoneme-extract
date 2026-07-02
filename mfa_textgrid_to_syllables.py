"""Convert an MFA TextGrid into syllable-level timestamps, using real
phoneme boundaries rather than dividing each word's duration evenly.
See README.md for the full pipeline.

Usage:
    python mfa_textgrid_to_syllables.py --textgrid mfa_output/song.TextGrid \
        --output syllables.json --min-duration 0.10
"""
import argparse
import json

import textgrid


def is_vowel(phone_label):
    # ARPABET vowels (english_us_arpa dictionary/acoustic model) carry a
    # trailing stress digit (0/1/2); consonants never do. So vowel
    # detection is just "does the label end in a digit" -- no hardcoded
    # phoneme list needed.
    return bool(phone_label) and phone_label[-1].isdigit()


def split_word_into_syllables(phones):
    """phones: list of (label, start, end) for one word's phones, in order.

    Splits at vowel nuclei. A consonant cluster sitting between two vowels
    is divided roughly in half (a simplified stand-in for the linguistic
    "maximal onset" principle) -- the exact phone assigned to each syllable
    matters less here than landing on a real phone boundary for timing.
    """
    vowel_idxs = [i for i, p in enumerate(phones) if is_vowel(p[0])]
    if not vowel_idxs:
        # No vowel detected (rare -- e.g. a purely consonantal interjection)
        if phones:
            return [(" ".join(p[0] for p in phones), phones[0][1], phones[-1][2])]
        return []

    boundaries = [0]
    for k in range(len(vowel_idxs) - 1):
        v1, v2 = vowel_idxs[k], vowel_idxs[k + 1]
        gap = v2 - v1 - 1  # consonants sitting between these two vowels
        split_at = v1 + 1 + (gap + 1) // 2
        boundaries.append(split_at)
    boundaries.append(len(phones))

    syllables = []
    for i in range(len(boundaries) - 1):
        chunk = phones[boundaries[i]:boundaries[i + 1]]
        if chunk:
            syllables.append((" ".join(p[0] for p in chunk), chunk[0][1], chunk[-1][2]))
    return syllables


SKIP_MARKS = {"", "sil", "sp", "spn"}  # silence / out-of-vocabulary markers MFA emits


def merge_short_syllables(syllables, min_duration):
    """Group syllables so every unit's *display window* (its start -> the
    next unit's start, i.e. how long its image stays on screen) is at least
    min_duration. Units accumulate forward: a unit keeps absorbing the
    following syllables only until its window reaches the threshold, then a
    new unit starts -- so a rapid sung run becomes several ~min_duration
    units rather than one long blob glued to the preceding syllable.
    The last unit's window extends to the end of the audio, so it always
    closes as-is."""
    if min_duration <= 0 or len(syllables) < 2:
        return syllables, 0

    merged = []
    folded = 0
    unit = None
    for i, syl in enumerate(syllables):
        if unit is None:
            unit = dict(syl)
        else:
            unit["text"] += " + " + syl["text"]
            if syl["word_i"] != unit["word_i"]:
                unit["word"] += " " + syl["word"]
                unit["word_i"] = syl["word_i"]
            unit["end"] = syl["end"]
            folded += 1
        next_start = syllables[i + 1]["start"] if i + 1 < len(syllables) else None
        if next_start is None or next_start - unit["start"] >= min_duration:
            merged.append(unit)
            unit = None
    return merged, folded


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--textgrid", required=True)
    parser.add_argument("--output", default="syllables.json")
    parser.add_argument("--min-duration", type=float, default=0.0,
                        help="Merge syllables whose on-screen window would be "
                             "shorter than this many seconds into the previous "
                             "syllable (0 = keep all)")
    args = parser.parse_args()

    tg = textgrid.TextGrid.fromFile(args.textgrid)
    word_tier = tg.getFirst("words")
    phone_tier = tg.getFirst("phones")

    phones = [(iv.mark.strip(), iv.minTime, iv.maxTime) for iv in phone_tier if iv.mark.strip()]

    syllables = []
    skipped_oov = 0
    for wi, w in enumerate(word_tier):
        word = w.mark.strip()
        if word.lower() in SKIP_MARKS:
            continue
        # Phones whose midpoint falls inside this word's interval belong to it
        word_phones = [p for p in phones if w.minTime <= (p[1] + p[2]) / 2 < w.maxTime]
        if not word_phones:
            skipped_oov += 1
            continue
        for label, start, end in split_word_into_syllables(word_phones):
            syllables.append({"text": label, "word": word, "word_i": wi,
                              "start": start, "end": end})

    syllables, folded = merge_short_syllables(syllables, args.min_duration)
    for syl in syllables:
        del syl["word_i"]

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(syllables, f, indent=2)

    print(f"Extracted {len(syllables)} syllables -> {args.output}")
    if folded:
        print(f"  ({folded} syllables shorter than {args.min_duration}s were "
              f"merged into their neighbor)")
    if skipped_oov:
        print(f"  ({skipped_oov} words had no aligned phones and were skipped -- "
              f"check MFA's output log for out-of-vocabulary warnings)")


if __name__ == "__main__":
    main()
