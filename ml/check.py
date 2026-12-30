"""Check the real model and see the top jobs for a CV.

    python -m ml.check                          sample CV and sample jobs
    python -m ml.check my_cv.pdf jobs.csv       your own files
"""
import csv
import sys
import time
from pathlib import Path

import ml

HERE = Path(__file__).parent


def main(cv=HERE / "tests/cvs/2_data_two_column.pdf", jobs_csv=HERE / "tests/data/sample_jobs.csv"):
    csv.field_size_limit(10_000_000)
    print("Loading the model (the first run downloads about 90 MB)...")
    ml.load_model()
    a, b, c = ml.embed_texts(["Python developer", "Django backend engineer", "Hospital nurse"])
    near, far = (sum(x * y for x, y in zip(a, other)) for other in (b, c))
    print(f"Numbers per text: {len(a)} (should be 384)")
    print(f"Python developer vs Django backend engineer: {near:.2f}")
    print(f"Python developer vs Hospital nurse:          {far:.2f}")
    if len(a) != 384 or near <= far:
        sys.exit("PROBLEM: the model is not working as expected.")

    with open(jobs_csv, encoding="utf-8-sig", newline="") as file:
        jobs = list(csv.DictReader(file))
    to_embed = [job for job in jobs if not job.get("embedding")]
    for job in to_embed:  # the same two steps the pipeline does for each job
        job["skills"] = job.get("skills") or ml.extract_skills(f"{job['title']}\n{job['description']}")
    for job, vector in zip(to_embed, ml.embed_texts([ml.job_text(job) for job in to_embed])):
        job["embedding"] = vector

    start = time.perf_counter()
    profile = ml.parse_cv(cv)
    results = ml.rank_jobs(profile, jobs, top_k=10)
    seconds = time.perf_counter() - start

    titles = {job["job_id"]: f"{job['title']} ({job['company']})" for job in jobs}
    print(f"\n{profile['name'] or 'CV'}: {', '.join(profile['skills'])}\n")
    for r in results:
        print(f"{r['score']:.0%}  {titles[r['job_id']]}\n      {r['reason']}")
    print(f"\nCV read and {len(jobs)} jobs ranked in {seconds:.2f} seconds (limit: 5)")


if __name__ == "__main__":
    main(*sys.argv[1:3])
