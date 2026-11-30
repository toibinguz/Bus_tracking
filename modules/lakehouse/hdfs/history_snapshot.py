"""Compatibility imports for the shared Silver core."""
from modules.lakehouse.pipeline.silver import merge_event, normalize_bus, normalize_incident, project_group  # noqa: F401  (re-export cho tests/lakehouse)
