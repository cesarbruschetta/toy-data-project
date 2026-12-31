import pytest

from etch.adapters.outbound.ssm_secret import SsmSecret


class FakeSsm:
    def __init__(self, *results):
        self.results, self.calls = list(results), []

    def get_parameter(self, **kwargs):
        self.calls.append(kwargs)
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return {"Parameter": {"Value": result}}


def test_reads_decrypted_value_once():
    ssm = FakeSsm("s3cret")
    secret = SsmSecret(ssm, "/etch/token")
    assert ssm.calls == []  # só lê quando for preciso
    assert [secret(), secret()] == ["s3cret", "s3cret"]
    assert ssm.calls == [{"Name": "/etch/token", "WithDecryption": True}]


def test_failure_is_not_cached():
    secret = SsmSecret(FakeSsm(RuntimeError("throttled"), "s3cret"), "/etch/token")
    with pytest.raises(RuntimeError):
        secret()
    assert secret() == "s3cret"
