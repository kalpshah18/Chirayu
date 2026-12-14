"""D3: the claims ledger is current with artifacts/ and the story documents carry no banned claims."""
import re

from tools import claims


def test_claims_ledger_matches_artifacts():
    assert claims.OUT.read_text(encoding="utf-8") == claims.render()


def test_story_documents_have_no_banned_claims():
    assert claims.check() == 0


def test_banned_scan_catches_a_banned_phrase():
    text = "Chirayu prevents fraud at GIFT."
    assert any(re.search(p, text, flags=re.IGNORECASE) for p, _ in claims.BANNED)
