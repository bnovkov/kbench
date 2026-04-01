import os
import sys
import glob
import time
import json
import cerberus
import tempfile
import subprocess
import logging as log
import util.git as git

from typing import Dict, Set, List
from multiprocessing import Process, Semaphore

from core.metric import MetricRegistry, SysctlMetric

from util.os import pushd
import core.schemas.workload_conf


class WorkloadRegistry:
    workloads: Dict[str, Dict] = {}
    benchmarks: Dict[str, Dict] = {}

    @staticmethod
    def load_workloads(target_workloads: Set[str]) -> None:
        for name in target_workloads:
            config_path = os.path.join("./benchmarks", f"{name}.conf")
            log.debug(f"Processing workload file {config_path}")

            # Validate the workload configuration file
            with open(config_path) as file:
                config = json.load(file)
            v = cerberus.Validator(core.schemas.workload_conf.schema)
            if not v.validate(config):
                raise ValueError(f"invalid workload configuration: {v.errors}")
            config = v.normalized(config)
            log.info(f"Registered workload '{name}'")

            bench_name = config["benchmark"]
            if bench_name in WorkloadRegistry.benchmarks:
                continue

            # Validate the benchmark configuration file
            config_path = os.path.join("./benchmarks", f"{name}.conf")
            with open(config_path) as file:
                config = json.load(file)

            v = cerberus.Validator(core.schemas.bench_conf.schema)
            if not v.validate(config):
                raise ValueError(f"{bench_name}: invalid benchmark configuration: {v.errors}")
            config = v.normalized(config)
            WorkloadRegistry.benchmarks[bench_name] = config
            log.info("Loaded benchmark configration for '%s'", bench_name)

    @staticmethod
    def setup_benchmarks():
        for name, config in WorkloadRegistry.benchmarks:
            with pushd(os.path.join("./build", name)):
                if len(os.listdir(".")) != 0:
                    continue
                os.mkdir("rundir")
                match config["src"]:
                    case {"git": args}:
                        git.setup_repo("src", args)
                    case _:
                        raise ValueError(f"'{name}': No setup procedure was specified")

    @staticmethod
    def run_workloads(verbose=False) -> Dict:
        sema = Semaphore(1)

        def run_paused(workload_conf: Dict, sema, time_output_file: str, silent: bool = None) -> None:
            env = workload_conf["env"] if "env" in workload_conf else None
            stdout = subprocess.DEVNULL if silent else None
            bench_conf = workload["benchmark"]
            cmd = f"time -p -o {time_output_file} -- {bench_conf['cmd']} {workload_conf['args']}"
            log.debug("exec: cwd: %s env: %s, cmd: %s", os.getcwd(), env, cmd)

            sema.acquire()
            subprocess.run(
                cmd, env=env, stdout=stdout
            )
            sema.release()

        results = {}
        for name, workload in WorkloadRegistry.workloads.items():
            run_results = {}

            for i in range(0, workload["iterations"]):
                run_results[i] = {}
                with tempfile.NamedTemporaryFile() as fp:
                    process = Process(
                        target=run_paused,
                        args=(workload, sema, {}),
                    )

                    log.info(f"Running '{name}', run #{i+1}")

                    sema.acquire()
                    process.start()

                    MetricRegistry.startSamplingThreads()
                    # Sample diffs before we start the process
                    MetricRegistry.sampleDiffMetrics()

                    start_ts = time.perf_counter()
                    sema.release()

                    process.join()
                    end_ts = time.perf_counter()
                    run_results[i]["time"] = end_ts - start_ts

                    MetricRegistry.stop_sampling_threads()
                    # Sample diffs after the process finished
                    MetricRegistry.sampleDiffMetrics()

                    # Save results
                    run_results[i]["metrics"] = MetricRegistry.fetchResults()

        results[name] = run_results

        return results
