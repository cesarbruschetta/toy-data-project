"""Leitura de segredos no SSM Parameter Store (SecureString), com cache por container."""

from functools import lru_cache

import boto3


@lru_cache(maxsize=None)
def _ssm():
    return boto3.client("ssm")


@lru_cache(maxsize=None)
def get_secret(name: str) -> str:
    """Lê e descriptografa o parâmetro. O valor fica em memória enquanto o container vive."""
    return _ssm().get_parameter(Name=name, WithDecryption=True)["Parameter"]["Value"]
