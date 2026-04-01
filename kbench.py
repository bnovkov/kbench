import os
import sys
import json
import signal
import cerberus
import argparse
import coloredlogs
import logging as log
import core.schemas.run_conf

from threading import Event
from datetime import datetime

from core.workload import WorkloadRegistry
from core.metric import MetricRegistry
from core.config import SysInfo, RunConfig
monitor_event = Event()
def handler(signum, frame):
    # Signal termination to sampling loop
    if args.action == "monitor":
        monitor_event.set()
    else:
        sys.exit(-1)

coloredlogs.install(level="INFO")

parser = argparse.ArgumentParser()
requiredArgs = parser.add_argument_group("required arguments")
requiredArgs.add_argument(
    "-a", "--action", choices=["setup", "run"], help="action", required=True
)

parser.add_argument(
    "-c", "--config", type=str, required=True, help="configuration file for benchmark run"
)

parser.add_argument(
    "-v", "--verbose", action="store_true", default=False, help="increase verbosity"
)

args = parser.parse_args()

if args.verbose:
    coloredlogs.install(level="DEBUG")
SysInfo.init()

signal.signal(signal.SIGINT, handler)

try:
    with open(args.config, mode="r") as file:
        run_config = json.load(file)

    v = cerberus.Validator(core.schemas.run_conf.schema)
    if not v.validate(run_config):
        raise ValueError(f"invalid run configuration: {v.errors}")

    t = datetime.now()
    config_name = os.path.splitext(os.path.basename(args.config))[0]
    result_filename = f"{config_name}-{t.strftime('%d%m%Y-%H%M')}.json"

    match args.action:
        case "setup":
            # Load all benchmarks and register them
            WorkloadRegistry.load_workloads(set(run_config["workloads"]))
            WorkloadRegistry.setup_benchmarks()
        case "run":
            WorkloadRegistry.load_workloads(set(run_config["workloads"]))

            # Load specified metrics
            MetricRegistry.load_metrics(set(run_config["metrics"]))
            results = WorkloadRegistry.run_workloads(args.verbose)

            # Add metadata
            results["uname"] = os.uname().version

            with open(os.path.join("./results", result_filename), "w") as file:
                json.dump(results, file)
            log.info("Wrote benchmarking results to '%s'", result_filename)

except Exception as e:
    log.exception(e, exc_info=True)
    exit(-1)
