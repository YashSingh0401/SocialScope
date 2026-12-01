"""Background analytics worker process (lease-based job runner + automatic live snapshot)."""

import argparse
import os
import time

from ml.pipeline import Analyzer
from pipelines.analytics_worker import process_next_job, refresh_live_stream_if_needed


def main():
    parser = argparse.ArgumentParser(description="SocialScope asynchronous analytics worker")
    parser.add_argument("--once", action="store_true", help="Drain queued jobs and refresh once, then exit")
    parser.add_argument("--worker-id", default="analytics-worker-1")
    args = parser.parse_args()

    analyzer = Analyzer()
    worker_mode = os.environ.get("WORKER_MODE", "automatic").lower()
    jobs_done = 0

    try:
        while True:
            try:
                job_id = process_next_job(analyzer, worker_id=args.worker_id)
                if job_id:
                    jobs_done += 1
                    print(f"[analytics_worker] Completed job {job_id}", flush=True)
                    continue

                if worker_mode == "automatic":
                    run_id = refresh_live_stream_if_needed(analyzer)
                    if run_id:
                        print(f"[analytics_worker] Published automatic live-stream run {run_id}", flush=True)
            except Exception as exc:
                print(f"[analytics_worker] Transient error: {exc}", flush=True)
                if args.once:
                    break
                time.sleep(3)
                continue

            if args.once:
                break
            time.sleep(3.0)
    except KeyboardInterrupt:
        pass

    print(f"[analytics_worker] Exiting after {jobs_done} jobs.")


if __name__ == "__main__":
    main()
