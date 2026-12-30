"""Loads every DAG as Airflow would. Fails on a file that doesn't load, a loop, or a DAG without retries."""
import sys
from airflow.dag_processing.dagbag import DagBag

bag = DagBag(dag_folder="dags")
bad = [f"{f}: {e.strip().splitlines()[-1]}" for f, e in bag.import_errors.items()]
bad += [f"{d}: {t.task_id} has no retries" for d, g in bag.dags.items() for t in g.tasks if not t.retries]
if not bag.dags and not bad: bad = ["no DAG was found"]
print("\n".join(bad) or "\n".join(f"{d}: {len(g.tasks)} tasks, loads fine" for d, g in bag.dags.items()))
sys.exit(bool(bad))
