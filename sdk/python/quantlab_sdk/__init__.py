"""QuantLab Python SDK.

Example:
    >>> from quantlab_sdk import QuantLabClient
    >>> client = QuantLabClient("http://127.0.0.1:8000")
    >>> client.health()["status"]
    'ok'
"""

from .client import QuantLabClient, connect
from .errors import QuantLabAPIError, QuantLabConnectionError, QuantLabError, QuantLabValidationError

__version__ = "0.2.0"
__all__ = [
    "QuantLabClient",
    "connect",
    "QuantLabError",
    "QuantLabConnectionError",
    "QuantLabAPIError",
    "QuantLabValidationError",
]
