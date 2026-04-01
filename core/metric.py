import tomllib
import cerberus
import datetime
import logging as log

from queue import Queue
from itertools import chain
from typing import List, Dict
from threading import Thread, Event

import core.config
import core.schemas.metrics_conf
import util.os


class Metric:
    def __init__(self, config_dict: Dict):
        # Fall back to default sampling rate if none was specified
        if "sampling_rate" in config_dict:
            self.sampling_rate = config_dict["sampling_rate"]

    def reset(self) -> None:
        pass

    def sample(self) -> None:
        pass

    def get_results(self, results_dict: Dict) -> None:
        pass


class SysctlMetric(Metric):
    def __init__(self, config_dict: Dict) -> None:
        super().__init__(config_dict)
        self.values: Dict[str, List[int]] = {}
        self.oids = config_dict["oids"]
        self.name = config_dict["name"]

        for oid in self.oids:
            self.values[oid] = []

        log.debug(f"Registered sysctl metric group: '{self.name}'")

    def sample(self) -> None:
        for oid in self.oids:
            self.values[oid].append(util.os.sysctl(oid))
            log.debug(f"Sampled sysctl '{oid}'")

    def get_results(self, results_dict: Dict) -> None:
        for oid in self.oids:
            results_dict["sysctl"][oid] = self.values[oid].copy()

    def reset(self) -> None:
        for oid in self.oids:
            self.values[oid].clear()

    def getName(self) -> str:
        return "sysctl"


class PsMetric(Metric):
    supported_stats: List[str] = {
        "time",
    }

    def __init__(self, configDict) -> None:
        super().__init__(configDict)

        self.valueDict = {}
        self.cmd = configDict["command"]
        self.stats = configDict["stats"]

        for stat in self.stats:
            if stat not in PsMetric.supported_stats:
                raise ValueError(f"Sampling 'ps' stat '{stat}' is not supported yet")

            self.valueDict[stat] = []

        log.debug(
            f"Registered 'ps' metric for process '{self.cmd}' - tracking '{self.stats}'"
        )

    def sample(self) -> None:
        procDict = util.os.procInfo(self.cmd)
        if procDict:
            for stat in self.stats:
                match stat:
                    case "time":
                        cpuTimeTimestamp = datetime.datetime.strptime(
                            procDict["cpu-time"], "%M:%S.%f"
                        ).timestamp()
                        self.valueDict[stat].append(cpuTimeTimestamp)
            log.debug(f"Sampled ps metric for '{self.cmd}'")
        else:
            log.warn(f"Unable to fetch process info for '{self.cmd}'")

    def getResults(self, resultsDict) -> None:
        resultsDict["ps"][self.cmd] = {}

        for stat in self.stats:
            resultsDict["ps"][self.cmd][stat] = self.valueDict[stat].copy()

    def reset(self) -> None:
        for stat in self.stats:
            self.valueDict[stat].clear()

    def getName(self):
        return "ps"


class MetricRegistry:
    diff_metrics: List[Metric] = []
    continuous_metrics: Dict[int, Metric] = {}
    tq: list[(Thread, Event)] = []

    @staticmethod
    def load_metrics(metrics_list: List[Dict]) -> None:
        v = cerberus.Validator(core.schemas.metrics_conf.schema)

        for config in metrics_list.items():
            ctor = None
            metric_class = next(iter(config))
            match metric_class:
                case "sysctl":
                    ctor = SysctlMetric
                case "ps":
                    ctor = PsMetric
                case _:
                    raise ValueError(f"'{metric_class}': Unknown metric class")
            if not v.validate(config):
                raise ValueError(f"invalid metrics configuration: {v.errors}")

            m = ctor(config)
            if "sampling_rate" in config:
                sampling_rate = config["sampling_rate"]
                if sampling_rate not in MetricRegistry.continuous_metrics:
                    MetricRegistry.continuous_metrics[sampling_rate] = []
                MetricRegistry.continuous_metrics[sampling_rate].append(m)
            else:
                MetricRegistry.diff_metrics.append(m)

    @staticmethod
    def sample_diff_metrics():
        for m in MetricRegistry.diff_metrics:
            m.sample()

    @staticmethod
    def start_sampling_threads():
        def sampling_thread(
            metrics: List[Metric], sampling_ms: int, stop: Event
        ) -> None:
            while not stop.wait(sampling_ms / 1000.0):
                for m in metrics:
                    m.sample()

        # Create threads for monitoring sysctls
        if len(MetricRegistry.continuous_metrics) == 0:
            return

        MetricRegistry.tq.clear()
        for sampling_rate, m in MetricRegistry.continuous_metrics.items():
            e = Event()
            t = Thread(
                target=sampling_thread,
                args=(m, sampling_rate, e),
            )
            MetricRegistry.tq.append((t, e))

            for t, _ in MetricRegistry.tq:
                t.start()

    @staticmethod
    def stop_sampling_threads():
        # Signal the monitoring threads to stop
        for _, e in MetricRegistry.tq:
            e.set()

        for t, _ in MetricRegistry.tq:
            t.join()

    @staticmethod
    def fetch_results():
        results = {"sysctl": {}, "ps": {}}
        for m in MetricRegistry.diff_metrics:
            m.get_results(results)
            m.reset()

        for metrics_list in MetricRegistry.continuous_metrics.values():
            for m in metrics_list:
                m.getResults(results)
                m.reset()

        return results

