"""Build the Kaggle notebook text for one job.

Kept as a builder (not a checked-in .ipynb) so the job spec travels inside the
notebook and no job data ever lands in the repo.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path


def build_notebook(job_id: str, spec: dict) -> str:
    here = Path(__file__).resolve().parents[3]
    worker = (here / "worker" / "kaggle" / "zvs_worker.py").read_text(encoding="utf-8")
    payload = base64.b64encode(json.dumps(spec, ensure_ascii=False).encode()).decode()
    header = (
        "import base64, json, os\n"
        f"JOB_ID = {job_id!r}\n"
        f"SPEC = json.loads(base64.b64decode({payload!r}).decode('utf-8'))\n"
        "os.environ.setdefault('ZVS_JOB_ID', JOB_ID)\n"
        "os.environ.setdefault('ZVS_SPEC', json.dumps(SPEC, ensure_ascii=False))\n"
    )
    body = worker.replace('if __name__ == "__main__":\n    main()', "main()")
    return header + "\n" + body
