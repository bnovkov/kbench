schema = {
    "sysctl": {
        "type": "list",
        "schema": {
            "type": "dict",
            "schema": {
                "name": {"required": True, "type": "string"},
                "sampling_rate": {"required": False, "type": "integer"},
                "oids": {"required": True, "type": "list"},
            },
        },
    },
    "ps": {
        "type": "list",
        "schema": {
            "type": "dict",
            "schema": {
                "command": {"required": True, "type": "string"},
                "stats": {"required": True, "type": "list"},
                "sampling_rate": {"required": False, "type": "integer"},
            },
        },
    },
}
