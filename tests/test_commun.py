"""Tests des réessais du téléchargement (sans réseau : les réponses sont simulées)."""

import pytest
import requests

from conso_elec.ingestion import commun


class FausseReponse:
    def __init__(self, code, contenu=b"ok"):
        self.status_code, self.contenu = code, contenu

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def iter_content(self, chunk_size):
        yield self.contenu


@pytest.fixture(autouse=True)
def sans_attente(monkeypatch):
    monkeypatch.setattr(commun.time, "sleep", lambda s: None)


def test_reessaie_apres_erreur_serveur_puis_reussit(monkeypatch, tmp_path):
    reponses = iter([FausseReponse(503), requests.Timeout("lent"), FausseReponse(200)])

    def faux_get(*args, **kwargs):
        r = next(reponses)
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(commun.requests, "get", faux_get)
    chemin = commun.telecharger("https://exemple", tmp_path / "f.bin")
    assert chemin.read_bytes() == b"ok"


def test_erreur_definitive_ne_reessaie_pas(monkeypatch, tmp_path):
    appels = []
    monkeypatch.setattr(commun.requests, "get",
                        lambda *a, **k: appels.append(1) or FausseReponse(404))
    with pytest.raises(requests.HTTPError):
        commun.telecharger("https://exemple", tmp_path / "f.bin")
    assert len(appels) == 1
    assert not (tmp_path / "f.bin").exists()  # aucun fichier partiel laissé
