from __future__ import annotations

import json
import random
import re
from pathlib import Path

from build_full_dataset import (
    TEST_APPS,
    TEST_CONTACTS,
    TEST_DATES,
    TEST_EMAILS,
    TEST_FILES,
    TEST_MSGS,
    TEST_NOTES,
    TEST_PLACES,
    TEST_QUERIES,
    TEST_REMINDERS,
    TEST_SONGS,
    TEST_TIMES,
    TRAIN_APPS,
    TRAIN_CONTACTS,
    TRAIN_DATES,
    TRAIN_EMAILS,
    TRAIN_FILES,
    TRAIN_MSGS,
    TRAIN_NOTES,
    TRAIN_PLACES,
    TRAIN_QUERIES,
    TRAIN_REMINDERS,
    TRAIN_SONGS,
    TRAIN_TIMES,
)

ALL_SLOTS: list[tuple[str, list[str]]] = [
    ("<EMAIL>", TRAIN_EMAILS + TEST_EMAILS),
    ("<APP>", TRAIN_APPS + TEST_APPS),
    ("<FILE>", TRAIN_FILES + TEST_FILES),
    ("<QUERY>", TRAIN_QUERIES + TEST_QUERIES),
    ("<LOC>", TRAIN_PLACES + TEST_PLACES),
    ("<SONG>", TRAIN_SONGS + TEST_SONGS),
    ("<REM>", TRAIN_REMINDERS + TEST_REMINDERS),
    ("<MSG>", TRAIN_MSGS + TEST_MSGS),
    ("<PERSON>", TRAIN_CONTACTS + TEST_CONTACTS),
    ("<NOTE>", [t for t, _ in TRAIN_NOTES + TEST_NOTES] + [c for _, c in TRAIN_NOTES + TEST_NOTES]),
    ("<TIME>", [s for s, _ in TRAIN_TIMES + TEST_TIMES]),
    ("<DATE>", [s for s, _ in TRAIN_DATES + TEST_DATES]),
]

FILLER_PREFIX = re.compile(r"^(?:umm|uh|hey monday|actually|please|real quick|yaar|arre bhai|matlab|bhai|sun|अरे|सुनो|ज़रा|भाई)\s+", re.I)


def skeletonize(text: str) -> str:
    s = FILLER_PREFIX.sub("", text.strip())
    low = s.lower()
    for tag, pool in ALL_SLOTS:
        for item in sorted(pool, key=len, reverse=True):
            low = re.sub(rf"\b{re.escape(item.lower())}\b", tag, low)
    low = re.sub(r"\b\d+\b", "<NUM>", low)
    low = re.sub(r"\s+", " ", low).strip(" .?!,")
    return low


def main() -> None:
    data_dir = Path(__file__).resolve().parent / "data"
    train = [json.loads(l) for l in (data_dir / "train.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    test = [json.loads(l) for l in (data_dir / "test.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

    tr_skel = {skeletonize(r["user"]) for r in train}
    te_skel = {skeletonize(r["user"]) for r in test}
    shared_skel = sorted(tr_skel & te_skel)

    print("TRAIN_SKELETONS", len(tr_skel), "TEST_SKELETONS", len(te_skel), "SHARED_SKELETONS", len(shared_skel))
    if shared_skel:
        print("SHARED_SAMPLE", shared_skel[:10])

    rng = random.Random(77)
    sample50 = rng.sample(train, 50)
    (data_dir / "sample_50.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in sample50) + "\n",
        encoding="utf-8",
    )
    for i, r in enumerate(sample50, 1):
        h = f" [hist: {r['history'][0]['content']}]" if r["history"] else ""
        out = json.dumps(r["assistant_json"], ensure_ascii=False)
        print(f"{i:02d} ({r['category']}/{r['language']}/{r['style']}){h}: {r['user']} => {out}")


if __name__ == "__main__":
    main()
