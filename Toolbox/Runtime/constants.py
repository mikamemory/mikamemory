"""Stable values owned by this package; runtime state and user configuration are separate."""

RUNTIME_LOCAL_HOST = '127.0.0.1'

RUNTIME_DEFAULT_ASGI_PORT = 8000

RUNTIME_POLL_INTERVAL_SECONDS = 0.1

# Conventional DNS loopback alias; IP validation still uses ipaddress.
RUNTIME_LOCAL_HOSTNAME = 'localhost'

# Errors and failure messages
RUNTIME_ERR_ARGUMENT_SEQUENCE = 'Pass an argument sequence, not a shell command.'
RUNTIME_ERR_INVALID_PROCESS_ARGUMENTS = 'Invalid process arguments.'
RUNTIME_ERR_INVALID_TIMEOUT = 'Timeout must be finite and nonnegative or None.'
RUNTIME_ERR_BATCH_ADAPTER_REQUIRED = 'Use an explicit native batch adapter.'
RUNTIME_ERR_IMPLICIT_SHELL = 'Shell execution is not implicit.'
RUNTIME_ERR_PROCESS_HANDLE = 'Expected a process handle.'
RUNTIME_ERR_INPUT_TYPE = 'Input must be bytes.'
RUNTIME_ERR_POLL_INTERVAL = 'Polling interval must be positive.'
RUNTIME_ERR_EXIT_BEFORE_READY = 'Owned process exited before readiness.'
RUNTIME_ERR_READINESS_NOT_CONFIRMED = 'Readiness not confirmed.'
RUNTIME_ERR_INVALID_PORT = 'Invalid port.'

# Text, encoding and platform vocabulary
RUNTIME_NUL = '\x00'
RUNTIME_WINDOWS_OS = 'nt'
RUNTIME_EMPTY_TEXT = ''
RUNTIME_WINDOWS_PLATFORM = 'win32'
RUNTIME_MACOS_PLATFORM = 'darwin'
RUNTIME_LINUX_PLATFORM = 'linux'
RUNTIME_TERMINAL_TITLE_PREFIX = '\x1b]0;'
RUNTIME_BELL = '\x07'

# Local contracts and vocabulary
RUNTIME_BATCH_SUFFIX = '.bat'
RUNTIME_COMMAND_SUFFIX = '.cmd'
RUNTIME_OPTION_SHELL = 'shell'
RUNTIME_FIELD_STDOUT = 'stdout'
RUNTIME_FIELD_STDERR = 'stderr'
RUNTIME_EXCLUSIVE_ADDRESS_OPTION = 'SO_EXCLUSIVEADDRUSE'
RUNTIME_FIELD_PATHS_EXIST = 'paths_exist'
RUNTIME_FIELD_HASHES = 'hashes'
RUNTIME_ASGI_TYPE = 'type'
RUNTIME_ASGI_LIFESPAN = 'lifespan'
RUNTIME_ASGI_STARTUP_COMPLETE = 'lifespan.startup.complete'
