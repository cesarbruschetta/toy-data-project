"""Segredo no SSM Parameter Store (SecureString), com cache por container."""


class SsmSecret:
    """
    Chamável que devolve o segredo, lido na primeira vez que for preciso.

    O valor fica em memória enquanto o container vive. Falha não entra no cache.
    """

    def __init__(self, ssm_client, name: str):
        self._client = ssm_client
        self._name = name
        self._value: str | None = None

    def __call__(self) -> str:
        if self._value is None:
            response = self._client.get_parameter(Name=self._name, WithDecryption=True)
            self._value = response["Parameter"]["Value"]
        return self._value
