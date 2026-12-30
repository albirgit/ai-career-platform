"""Measure the ranking on CV-job pairs that a person has labelled, and suggest better settings.

    python -m ml.evaluate                                 sample pairs
    python -m ml.evaluate pairs.csv jobs.csv cv_folder    your own

pairs.csv columns: cv_file, job_id, label (2 = good match, 1 = partly, 0 = not a match)
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

import ml
from ml import matcher
from ml.skills import add_implied, is_scored

DATA = Path(__file__).parent / "tests"


def load(pairs_csv, jobs_csv, cv_folder):
    """For each pair: CV, label, raw similarity, matched skill count, wanted skill count."""
    csv.field_size_limit(10_000_000)
    with open(jobs_csv, encoding="utf-8-sig", newline="") as file:
        jobs = {row["job_id"]: row for row in csv.DictReader(file)}
    by_cv = defaultdict(list)
    with open(pairs_csv, encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            by_cv[row["cv_file"]].append((jobs[row["job_id"]], int(row["label"])))
    rows = []
    for cv, pairs in by_cv.items():
        profile = ml.parse_cv(Path(cv_folder) / cv)
        have = add_implied(profile["skills"])
        for job, _ in pairs:
            job["skills"] = matcher.job_skills(job)
        cosines = matcher.similarities(profile, [job for job, _ in pairs])
        for (job, label), cosine in zip(pairs, cosines):
            matched, missing = matcher.compare_skills(have, job["skills"])
            scored = sum(map(is_scored, matched))
            rows.append((cv, label, float(cosine), scored, scored + len(missing), job["title"]))
    return rows


def order_accuracy(rows, scores) -> float:
    """How often the better-labelled job of the same CV gets the higher score."""
    right = total = 0
    for i, a in enumerate(rows):
        for j, b in enumerate(rows):
            if a[0] == b[0] and a[1] > b[1]:
                total += 1
                right += 1.0 if scores[i] > scores[j] else 0.5 if scores[i] == scores[j] else 0.0
    return right / total if total else float("nan")


def main(pairs_csv=DATA / "data/eval_pairs.csv", jobs_csv=DATA / "data/sample_jobs.csv", cv_folder=DATA / "cvs"):
    rows = load(pairs_csv, jobs_csv, cv_folder)

    def score_all(**settings):
        return [matcher.blend(r[2], r[3], r[4], **settings) for r in rows]

    print(f"{len(rows)} pairs, current settings\n")
    for row, score in sorted(zip(rows, score_all()), key=lambda x: (x[0][0], -x[1])):
        print(f"  label {row[1]}  score {score:.0%}  similarity {row[2]:.2f}  "
              f"skills {row[3]}/{row[4]}  {row[0]} -> {row[5]}")
    for label, name in ((2, "good"), (1, "partly"), (0, "not a match")):
        values = [s for r, s in zip(rows, score_all()) if r[1] == label]
        if values:
            print(f"  average score for {name}: {np.mean(values):.0%}")
    print(f"  order correct: {order_accuracy(rows, score_all()):.0%}")

    cosines = [r[2] for r in rows]
    low, high = (round(float(np.percentile(cosines, p)), 2) for p in (10, 90))
    if high - low < 0.05:
        sys.exit("\nAll similarities are nearly the same, so no range can be suggested. Add more varied pairs.")
    print(f"\nSuggested range from these pairs: SIMILARITY_LOW = {low}, SIMILARITY_HIGH = {high}")
    print("Order correct with that range, by skills weight:")
    for weight in (0.0, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8):
        accuracy = order_accuracy(rows, score_all(skills_weight=weight, low=low, high=high))
        print(f"  SKILLS_WEIGHT {weight:.1f}, SIMILARITY_WEIGHT {1 - weight:.1f}: {accuracy:.0%}")
    print("\nWith under about 50 pairs, small differences here are noise. Change the values in ml/matcher.py.")


if __name__ == "__main__":
    main(*sys.argv[1:4])
