import io
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from PIL import Image

from app.ai import _contains_secret_leak, assess_claim_answers, embed_text, extract_evidence, generate_verification_questions
from app.config import Settings
from app.media import sanitize_image
from app.scoring import compute_match_score, cosine_similarity


def _cfg() -> Settings:
    return Settings("https://abcdefghijklmnopqrst.supabase.co", "sb_publishable_test", "http://127.0.0.1:5173")


def test_sanitize_image_strips_exif_and_rejects_bad_types():
    img = Image.new("RGB", (64, 48), color=(20, 40, 60))
    exif = img.getexif()
    exif[0x010F] = "SecretPhoneBrand"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    clean, mime, w, h = sanitize_image(buf.getvalue())
    assert mime == "image/jpeg"
    assert (w, h) == (64, 48)
    with Image.open(io.BytesIO(clean)) as reloaded:
        assert len(reloaded.getexif()) == 0

    with pytest.raises(ValueError):
        sanitize_image(b"<svg><script>alert(1)</script></svg>")


def test_hybrid_scoring_invites_matching_pair_and_suppresses_impossible_order():
    cfg = _cfg()
    t_lost = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    t_found = t_lost + timedelta(minutes=40)

    v1, space1 = embed_text(cfg, "Wireless earbuds white charging case oval")
    v2, space2 = embed_text(cfg, "White wireless earbuds in oval charging case")
    assert len(v1) == 768
    assert space1 == space2
    cos = cosine_similarity(v1, v2)

    good = compute_match_score(
        lost_category="Electronics",
        found_category="Electronics",
        lost_zone="North Library",
        found_zone="Library entrance",
        lost_time=t_lost,
        found_time=t_found,
        lost_obs={"colour": "white"},
        found_obs={"colour": "white"},
        lost_text="Wireless earbuds white oval case",
        found_text="White earbuds in oval charging case",
        text_cosine=cos,
        image_cosine=None,
    )
    assert good.visual is None
    assert good.coverage == 0.70
    assert good.total >= 0.78
    assert good.status == "invited"

    impossible = compute_match_score(
        lost_category="Drinkware",
        found_category="Drinkware",
        lost_zone="North Library",
        found_zone="North Library",
        lost_time=t_lost,
        found_time=t_lost - timedelta(hours=3),
        lost_obs={"colour": "blue"},
        found_obs={"colour": "blue"},
        lost_text="Steel water bottle",
        found_text="Steel water bottle",
        text_cosine=0.95,
        image_cosine=None,
    )
    assert impossible.status == "suppressed"
    assert "precedes" in (impossible.contradiction or "")


def test_deterministic_ai_fallback_and_secret_leak_guard():
    cfg = _cfg()
    extracted = extract_evidence(cfg, "Canvas backpack", "Bags", "Olive canvas backpack with zipper", "", [])
    assert extracted.mode == "deterministic_fallback"
    assert extracted.colour == "olive"
    assert extracted.material == "canvas"
    assert extracted.brand == "unknown"

    questions, mode = generate_verification_questions(cfg, "Wireless earbuds", "White case", "Engraved initials PK-77 inside lid")
    assert mode == "deterministic_fallback"
    assert questions and not _contains_secret_leak(questions[0]["prompt"], "Engraved initials PK-77 inside lid")
    assert _contains_secret_leak("Does it have PK-77 inside?", "Engraved initials PK-77 inside lid")

    good_ans = assess_claim_answers(cfg, questions, [{"question_id": "q1", "text": "It has engraved initials PK-77 inside the lid"}], "Engraved initials PK-77 inside lid")
    assert good_ans["recommendation"] == "consistent"
    bad_ans = assess_claim_answers(cfg, questions, [{"question_id": "q1", "text": "Blue sticker on back"}], "Engraved initials PK-77 inside lid")
    assert bad_ans["recommendation"] == "mismatch"
