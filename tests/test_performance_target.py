import pytest

from performance.target import require_local_target


@pytest.mark.parametrize("url", ["https://example.com", "http://192.168.1.1:8080",
                                     "http://127.0.0.1:8080/path", "http://user:pass@localhost:8080"])
def test_load_target_refuses_external_or_ambiguous_origins(url):
    with pytest.raises(ValueError):
        require_local_target(url)


def test_load_target_accepts_the_isolated_server_origin():
    assert require_local_target("http://127.0.0.1:12345") == "http://127.0.0.1:12345"
