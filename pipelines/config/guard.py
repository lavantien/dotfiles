from pipelines.config import NAME

ACTIVE_OPTION = "--active"
CAP_GB = 16
COMMAND = "guard"
COMMAND_PATH_END = "/\"' "
DECODE_ERRORS = "replace"
GIB = 2**30
LOCAL_TIME_FORMAT = "%Y-%m-%d %H:%M %z"
LOG_OPTION = "--log"
NODE = "node"
OPTION_PREFIX = "--"
PROGRESS_DIR_OPTION = "--progress-dir"
QUOTA_GLOB = (
    ".claude/plugins/cache/zai-coding-plugins/glm-plan-usage/*/skills/usage-query-skill/scripts/query-usage.mjs"
)
QUOTA_HALT_PERCENT = 95
QUOTA_LIMIT_TYPE = "TOKENS_LIMIT"
QUOTA_MARKER = "Quota limit data:"
QUOTA_RESET_EARLIEST_MS = 10**12
QUOTA_RESET_LIMIT_MS = 10**13
QUOTA_TIMEOUT_SECONDS = 60
SECONDS_PER_MINUTE = 60
SILENCE_MINUTES = 30
STAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
UNKNOWN = "unknown"
USAGE = (
    f"usage: python -m {NAME} {COMMAND} [{PROGRESS_DIR_OPTION} <folder>] "
    f"[{ACTIVE_OPTION} <file name> ...] [{LOG_OPTION} <file>]"
)
