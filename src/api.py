# =========================================================
# API Module
# =========================================================

# Import libraries
import uuid
import threading

from    datetime   import datetime
from    flask      import Flask, request, jsonify
from    app        import run_once

app = Flask(__name__)
JOBS = {}

# Background job runner
def _run_job(job_id, input_csv, month, output_root):
    JOBS[job_id]["status"] = "running"
    JOBS[job_id]["started_at"] = datetime.utcnow().isoformat() + "Z"

    try:
        result = run_once(input_csv, month, output_root)
        JOBS[job_id]["status"] = "completed"
        JOBS[job_id]["result"] = {
            "month": result["month"],
            "xml_path": result["xml_path"],
            "alerts": result["quality_report"].get("alerts", []),
        }
    except Exception as e:
        JOBS[job_id]["status"] = "failed"
        JOBS[job_id]["error"] = str(e)

    JOBS[job_id]["finished_at"] = datetime.utcnow().isoformat() + "Z"

# API endpoint to start report
@app.post("/run")
def run_report():
    payload = request.get_json(silent=True) or {}

    input_csv = payload.get("input_csv")
    month = payload.get("month")
    output_root = payload.get("output_root", "./outputs")

    if not input_csv:
        return jsonify({"error": "input_csv is required"}), 400

    job_id = str(uuid.uuid4())
    JOBS[job_id] = {
        "status": "queued",
        "created_at": datetime.utcnow().isoformat() + "Z",
        "started_at": None,
        "finished_at": None,
        "result": None,
        "error": None,
    }

    t = threading.Thread(target=_run_job, args=(job_id, input_csv, month, output_root), daemon=True)
    t.start()

    return jsonify({"job_id": job_id, "status": "queued"}), 202

# API endpoint to check job status
@app.get("/status/<job_id>")
def status(job_id):
    job = JOBS.get(job_id)
    if not job:
        return jsonify({"error": "job_id not found"}), 404
    return jsonify({"job_id": job_id, **job}), 200
