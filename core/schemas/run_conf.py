import core.schemas.metrics_conf

schema = {
    "workloads": {"required": True, "type": "list", "default": []},
    "metrics": {"required": True, "type": "list", "default": [], "schema": core.schemas.metrics_conf.schema},
}
