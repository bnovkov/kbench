import os
import subprocess
import logging as log

from typing import Dict

def setup_repo(name: str, args: Dict) -> None:
    cmd = ["git", "clone", "--depth=1", args["url"]]

    if "branch" in args:
        cmd.append(f"--branch {args['branch']}")
    cmd.append(name)

    log.info(f"Running '{cmd}'")
    subprocess.run(cmd, check=True)
