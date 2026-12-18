"""Only select the OS vault. Never fall back to a plaintext keyring."""

import json
import sys

SERVICE = "io.github.caojiafeng76.Fanyi"


class CredentialError(Exception):
    pass


def backend():
    if sys.platform == "darwin":
        from keyring.backends.macOS import Keyring
    else:
        from keyring.backends.SecretService import Keyring
    return Keyring()


def read(path):
    try:
        data = json.loads(backend().get_password(SERVICE, str(path.resolve())) or "{}")
        return data.get("deepseek", ""), data.get("doubao", "")
    except Exception as exc:
        raise CredentialError from exc


def write(path, translator, speech):
    try:
        vault = backend()
        user = str(path.resolve())
        if translator or speech:
            vault.set_password(
                SERVICE, user, json.dumps(dict(deepseek=translator, doubao=speech))
            )
        elif vault.get_password(SERVICE, user) is not None:
            vault.delete_password(SERVICE, user)
    except Exception as exc:
        raise CredentialError from exc
