import os
import json
import cerberus
import logging as log

from typing import Set, Dict
from jinja2 import Template

import core
import core.setup as setup
from core.config import SysInfo
from core import runners
from util.os import pushd

class BenchmarkRegistry:
    registry: Dict[str, Dict] = {}

