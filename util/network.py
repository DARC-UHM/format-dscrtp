"""
Shared connection for the WoRMS and VARS lookups. Retries when a server drops the connection or returns an error,
and gives up on a request that hangs instead of waiting forever.
"""

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

TIMEOUT_SECONDS = 60  # how long to wait for a server to respond before trying again

# try again up to 5 times, waiting longer each time (0, 4, 8, 16, 32 seconds)
_retry = Retry(
    total=5,
    backoff_factor=2,
    status_forcelist=[429, 500, 502, 503, 504],
    raise_on_status=False,  # after the last try, return the error response instead of raising
)
_session = requests.Session()
_session.mount('http://', HTTPAdapter(max_retries=_retry))
_session.mount('https://', HTTPAdapter(max_retries=_retry))


def get(url: str) -> requests.Response:
    """
    Sends a GET request, trying again if the connection drops or the server returns an error.
    """
    return _session.get(url, timeout=TIMEOUT_SECONDS)
