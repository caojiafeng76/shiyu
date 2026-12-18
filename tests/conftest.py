import pytest

from desktop import credentials


@pytest.fixture(autouse=True)
def fake_vault(monkeypatch):
    entries = {}

    class Vault:
        def set_password(self, service, user, value):
            entries[service, user] = value

        def get_password(self, service, user):
            return entries.get((service, user))

        def delete_password(self, service, user):
            del entries[service, user]

    monkeypatch.setattr(credentials, "backend", Vault)
    return entries
