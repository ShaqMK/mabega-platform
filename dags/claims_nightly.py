"""The nightly load, for Airflow. GitHub only checks that this file loads: it isn't running anywhere yet."""
import pendulum
from airflow.sdk import dag, task

@dag(schedule="0 2 * * *", start_date=pendulum.datetime(2026, 10, 1, tz="Africa/Nairobi"), catchup=False, tags=["mabega"], default_args={"retries": 2})
def claims_nightly():
    @task.bash
    def fetch(): return "aws s3 sync s3://$LANDING/ /data/landing --no-progress"

    @task.bash
    def build_and_test(): return "docker run --rm -v /data/landing:/landing -v /data/out:/out $IMAGE"

    @task.bash
    def publish(): return "python ci/publish.py prod /data/out"

    a = fetch()
    a >> build_and_test() >> publish() >> a

claims_nightly()
