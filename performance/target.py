"""The load harness accepts only its own loopback HTTP server."""
from urllib.parse import urlsplit


def require_local_target(url):
    value = urlsplit(url)
    if (value.scheme != "http" or value.hostname not in {"127.0.0.1", "localhost"}
            or not value.port or value.username or value.password or value.path
            or value.query or value.fragment):
        raise ValueError("Only a loopback HTTP origin with an explicit port is allowed")
    return url
