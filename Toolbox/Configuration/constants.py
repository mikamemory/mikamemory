"""Stable values owned by this package; runtime state and user configuration are separate."""

CONFIGURATION_TEXT_SEPARATOR = '\n\n'

# Format and text
CONFIGURATION_JSON_FORMAT = 'json'
CONFIGURATION_TOML_FORMAT = 'toml'
CONFIGURATION_TEXT_ENCODING = 'utf-8'
CONFIGURATION_SUFFIX_SEPARATOR = '.'
CONFIGURATION_LINE_ENDING = '\n'
CONFIGURATION_WORD_SEPARATOR = ' '
CONFIGURATION_JSON_SUFFIX = CONFIGURATION_SUFFIX_SEPARATOR + CONFIGURATION_JSON_FORMAT
CONFIGURATION_JSON_INDENT = 2

# Policy record fields
CONFIGURATION_POLICY_VALUE = 'value'

# Messages
CONFIGURATION_ERR_LAYER_MAPPING = 'Configuration layers must be mappings.'
CONFIGURATION_ERR_DECODER = 'Supply a supported format or a decoder.'
CONFIGURATION_ERR_ALIAS_CYCLE = 'Circular configuration alias.'
CONFIGURATION_ERR_SETTINGS_MAPPING = 'Expected a settings mapping.'
CONFIGURATION_ERR_DATA_BYTES = 'Configuration data must be bytes.'
CONFIGURATION_ERR_STALE_SAVE = 'File changed; reload before saving.'
CONFIGURATION_ERR_BYTE_LIMIT = 'Configuration exceeds supplied byte limit.'
CONFIGURATION_ERR_BACKUP_PATH = 'Backup must be a different file.'
CONFIGURATION_ERR_CHANGED_VALIDATION = 'File changed during validation.'
CONFIGURATION_ERR_ENCODER_REQUIRED = 'Supply an encoder for this configuration format.'
CONFIGURATION_ERR_ENCODER_BYTES = 'Configuration encoder must return bytes.'
CONFIGURATION_ERR_STALE_REMOVE = 'File changed; reload before removing override.'
CONFIGURATION_ERR_CHANGED_REMOVAL = 'File changed during removal.'
CONFIGURATION_ERR_SETTINGS_KEYS = 'Unknown settings: {unknown}; missing settings: {missing}.'
CONFIGURATION_ERR_INTEGER = 'Expected an integer limit at {key}.'
CONFIGURATION_ERR_BOUNDS = 'Configured limit {key} outside supplied bounds.'
CONFIGURATION_LIMIT_NOTICE = 'Configured limit {namespace}.{key} = {value:,}. Reason: {reason}.'
CONFIGURATION_LIMIT_OBSERVED = ' Observed: {observed:,}.'
