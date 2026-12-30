"""BeautyReview.my daily pipeline: Bronze -> Silver -> AI -> Gold."""
import glob
import logging
import os
import subprocess
import sys
from datetime import timedelta

import pendulum
from airflow.decorators import dag, task
from airflow.exceptions import AirflowSkipException

PROJECT = os.getenv("PROJECT_DIR", "/opt/airflow/project")
AI_PYTHON = os.getenv("AI_PYTHON", sys.executable)      # Python that has sentence-transformers


def use_project():
    """Run inside the project folder so relative paths like data/lake/... work."""
    os.chdir(PROJECT)
    if f"{PROJECT}/src" not in sys.path:
        sys.path.insert(0, f"{PROJECT}/src")


def run_script(path, python=sys.executable):
    """Run a script as its own process. The task fails if the script fails."""
    result = subprocess.run([python, path], cwd=PROJECT, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(result.stdout)
    result.check_returncode()



def run_ai_script(path):
    """Run AI scripts from the project folder using the AI environment."""
    script_path = os.path.join(PROJECT, path)

    if not os.path.isfile(script_path) or os.path.getsize(script_path) == 0:
        raise AirflowSkipException(f"{path} is missing or empty (Part 2)")

    run_script(path, AI_PYTHON)


def alert_on_failure(context):
    ti = context["task_instance"]
    logging.error("ALERT: task %s failed on %s. Log: %s", ti.task_id, context["ds"], ti.log_url)


default_args = {
    "owner": "group40",
    "retries": 2,
    "retry_delay": timedelta(minutes=1),
    "execution_timeout": timedelta(hours=1),
    "on_failure_callback": alert_on_failure,
}

# Data that failed a check once will fail again, so these tasks stop the run at once.
NO_RETRY = {"retries": 0}
# Run when nothing before it failed. Skipped optional steps (people pack, AI) are allowed.
SKIP_OK = {"trigger_rule": "none_failed"}


@dag(
    dag_id="beautyreview_pipeline",
    schedule="0 6 * * *",                                   # 6:00 am every day
    start_date=pendulum.datetime(2026, 12, 1, tz="Asia/Kuala_Lumpur"),
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["tttc3213", "group40"],
)
def beautyreview_pipeline():

    # ---------- Bronze ----------
    @task
    def upload_kaggle_to_bronze():
        use_project()
        from lake import BUCKET, get_s3
        s3 = get_s3()
        if BUCKET not in [b["Name"] for b in s3.list_buckets().get("Buckets", [])]:
            s3.create_bucket(Bucket=BUCKET)
        run_script("scripts/upload_to_bronze.py")

    @task
    def extract_open_beauty_facts():
        use_project()
        pattern = "data/lake/bronze/open_beauty_facts/*.json"
        before = set(glob.glob(pattern))
        run_script("scripts/extract_obf_api.py")
        # The script ends normally even when the API is down, so check that it saved something.
        if not set(glob.glob(pattern)) - before:
            raise RuntimeError("Open Beauty Facts returned no data")

    @task
    def upload_api_and_people_to_bronze():
        run_script("scripts/upload_other_bronze.py")

    # ---------- Silver: each transform stops the pipeline if a quality check fails ----------
    @task(**NO_RETRY)
    def transform_silver():
        use_project()
        import transform_silver
        transform_silver.run()

    @task(**NO_RETRY)
    def transform_obf():
        use_project()
        import transform_obf
        transform_obf.run()

    @task(**NO_RETRY)
    def transform_people():
        use_project()
        if not os.path.exists("data/raw/people_pack/people.csv"):
            raise AirflowSkipException("The people pack is not in data/raw/people_pack/")
        import transform_people
        transform_people.run()

    @task(**SKIP_OK)
    def load_silver():
        use_project()
        import load_silver
        load_silver.run()

    @task
    def apply_governance():
        use_project()
        import apply_governance
        apply_governance.run()

    # ---------- AI (Part 2) ----------
    @task
    def generate_embeddings():
        run_ai_script("scripts/generate_embeddings.py")

    @task(**SKIP_OK)
    def tag_complaints():
        run_ai_script("scripts/complaint_tagging.py")

    # ---------- Gold ----------
    @task(**NO_RETRY, **SKIP_OK)
    def build_gold():
        use_project()
        import load_gold
        load_gold.run()

    kaggle, api = upload_kaggle_to_bronze(), extract_open_beauty_facts()
    others = upload_api_and_people_to_bronze()
    silver, obf, people = transform_silver(), transform_obf(), transform_people()
    loaded = load_silver()

    kaggle >> silver
    [kaggle, api] >> others
    [silver, others] >> obf
    others >> people
    [obf, people] >> loaded >> apply_governance() >> generate_embeddings() >> tag_complaints() >> build_gold()


beautyreview_pipeline()
