"""ShredIt - secure delete that leaves nothing to recover."""

from .core import (
    VERSION,
    ShredItem,
    ShredOptions,
    estimate_time,
    execute_shred,
    human_size,
    list_audits,
    plan_shred,
    sha256_of,
    shred_file,
    summarize,
)

__all__ = [
    "VERSION", "ShredItem", "ShredOptions", "estimate_time", "execute_shred",
    "human_size", "list_audits", "plan_shred", "sha256_of", "shred_file",
    "summarize",
]
__version__ = VERSION
