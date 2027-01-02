"""Config file error in a MPF config file."""
from mpf.exceptions.base_error import BaseError


class ConfigFileError(BaseError):

    """Error in a config file found."""

    # pylint: disable-msg=too-many-arguments
    def __init__(self, message, error_no, logger_name, context=None, url_name=None, filename=None, line=None):
        """Initialize config file error."""
        super().__init__(message, error_no, logger_name, context, url_name, filename=filename, line=line)

    def get_short_name(self):
        """Return short name."""
        return "CFE"

    def get_long_name(self):
        """Return long name."""
        return "Config File Error"
