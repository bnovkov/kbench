import os
import tomllib
import logging as log
import cerberus

import util.os
import core.schemas.bench_conf
import core.schemas.run_conf


class Defaults:
    samplingRate = 1000


class SysInfo:
    def init():
        SysInfo.ncpu = util.os.sysctl("hw.ncpu")
        SysInfo.build_dir = os.getcwd()
        log.debug(f"Number of CPUs: {SysInfo.ncpu}")


class RunConfig:
    defaultConfigPath = "config/default.toml"

    def __init__(self, args):
        self.action = args.action

        self.configPath = args.config
        if not self.configPath:
            self.configPath = RunConfig.defaultConfigPath
            log.info("Configuration file not specified - falling back to default.toml")

        with open(self.configPath, mode="rb") as file:
            config = tomllib.load(file)

        self.validateConfig(config)

        self.metricsPath = config["metrics"]
        self.workloadSet = None
        if "workloads" in config:
            self.workloadSet = set(config["workloads"])

    def validateConfig(self, config):
        v = cerberus.Validator(core.schemas.run_conf.schema)
        if not v.validate(config):
            raise ValueError(f"invalid run configuration: {v.errors}")
