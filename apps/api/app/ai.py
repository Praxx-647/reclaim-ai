import hashlib
import math
import re
from typing import Literal

from pydantic import BaseModel, Field

from .config import Settings

EMBEDDING_DIM = 768

COLORS = ("black", "white", "silver", "grey", "gray", "blue", "red", "green", "olive", "gold", "brown", "pink")
MATERIALS = ("metal", "steel", "aluminum", "canvas", "leather", "plastic", "silicone", "fabric", "glass", "paper")


class ExtractedSchema(BaseModel):
    item_type: str = Field(default="unknown", max_length=60)
    brand: str = Field(default="unknown", max_length=60)
    colour: str = Field(default="unknown", max_length=40)
    material: str = Field(default="unknown", max_length=40)
    distinctive_notes: str = Field(default="unknown", max_length=160)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class ExtractedEvidence(BaseModel):
    item_type: str
    brand: str
    colour: str
    material: str
    distinctive_notes: str
    confidence: float
    mode: Literal["gemini", "deterministic_fallback"]
    model: str


class QuestionSchema(BaseModel):
    questions: list[str] = Field(min_length=1, max_length=2)


class AssessmentSchema(BaseModel):
    recommendation: Literal["consistent", "uncertain", "mismatch"]
    confidence: float = Field(ge=0.0, le=1.0)
    summary: str = Field(max_length=240)


def _normalize(vec: list[float]) -> list[float]:
    if len(vec) != EMBEDDING_DIM or any(not math.isfinite(x) for x in vec):
        raise ValueError("Invalid embedding dimension or non-finite value.")
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 1e-12:
        raise ValueError("Zero-norm embedding rejected.")
    return [x / norm for x in vec]


def _hash_embedding(text: str) -> list[float]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    if not tokens:
        tokens = ["empty"]
    vec = [0.0] * EMBEDDING_DIM
    features = list(tokens) + [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]
    for token in tokens:
        if len(token) >= 4:
            features.extend(token[i : i + 3] for i in range(len(token) - 2))
    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % EMBEDDING_DIM
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign
    return _normalize(vec)


def _fallback_extract(name: str, category: str, summary: str, attributes: str) -> ExtractedEvidence:
    combined = f"{name} {summary} {attributes}".lower()
    colour = next((c for c in COLORS if re.search(rf"\b{re.escape(c)}\b", combined)), "unknown")
    material = next((m for m in MATERIALS if re.search(rf"\b{re.escape(m)}\b", combined)), "unknown")
    item_type = name.strip()[:60] if name.strip() else category or "unknown"
    return ExtractedEvidence(
        item_type=item_type,
        brand="unknown",
        colour=colour,
        material=material,
        distinctive_notes=attributes.strip()[:160] or "unknown",
        confidence=0.55,
        mode="deterministic_fallback",
        model="heuristic-v1",
    )


def _generate_json(cfg: Settings, contents: object, schema: type[BaseModel], temperature: float):
    from google import genai
    from google.genai import types
    from google.genai.errors import ClientError

    client = genai.Client(api_key=cfg.gemini_api_key)
    candidates = [cfg.generation_model]
    for fallback_model in ("gemini-3.5-flash", "gemini-3.5-flash-lite"):
        if fallback_model not in candidates:
            candidates.append(fallback_model)

    last_err: Exception | None = None
    for model_name in candidates:
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=temperature,
                ),
            )
            return schema.model_validate_json(resp.text or "{}"), model_name
        except ClientError as exc:
            last_err = exc
            if exc.code == 404:
                continue
            raise
    if last_err:
        raise last_err
    raise RuntimeError("No generation model available")


def extract_evidence(
    cfg: Settings,
    name: str,
    category: str,
    summary: str,
    attributes: str,
    images: list[tuple[bytes, str]],
) -> ExtractedEvidence:
    if not cfg.gemini_ready:
        return _fallback_extract(name, category, summary, attributes)
    try:
        from google.genai import types

        prompt = (
            "Extract visible/public item attributes for a campus lost-and-found report. "
            "Use 'unknown' whenever a field is absent or ambiguous. Do not invent brands or serial numbers.\n"
            f"Name: {name}\nCategory: {category}\nDescription: {summary}\nReported attributes: {attributes or 'none'}"
        )
        contents: list[object] = [prompt]
        for raw, mime in images[:3]:
            contents.append(types.Part.from_bytes(data=raw, mime_type=mime))
        parsed, actual_model = _generate_json(cfg, contents, ExtractedSchema, 0.1)
        return ExtractedEvidence(
            item_type=parsed.item_type or "unknown",
            brand=parsed.brand or "unknown",
            colour=parsed.colour or "unknown",
            material=parsed.material or "unknown",
            distinctive_notes=parsed.distinctive_notes or "unknown",
            confidence=parsed.confidence,
            mode="gemini",
            model=actual_model,
        )
    except Exception:
        return _fallback_extract(name, category, summary, attributes)


def embed_text(cfg: Settings, text: str) -> tuple[list[float], str]:
    clean = text.strip() or "unknown item"
    if cfg.gemini_ready:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=cfg.gemini_api_key)
            resp = client.models.embed_content(
                model=cfg.embedding_model,
                contents=clean,
                config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIM),
            )
            values = list(resp.embeddings[0].values)
            return _normalize(values), f"gemini:{cfg.embedding_model}:768"
        except Exception:
            pass
    return _hash_embedding(clean), "fallback:hash768:v1"


def embed_image(cfg: Settings, image_bytes: bytes, mime_type: str) -> tuple[list[float], str] | None:
    if not cfg.gemini_ready:
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=cfg.gemini_api_key)
        resp = client.models.embed_content(
            model=cfg.embedding_model,
            contents=[types.Part.from_bytes(data=image_bytes, mime_type=mime_type)],
            config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIM),
        )
        values = list(resp.embeddings[0].values)
        return _normalize(values), f"gemini:{cfg.embedding_model}:768"
    except Exception:
        return None


def _contains_secret_leak(prompt: str, private_detail: str) -> bool:
    stop = {"with", "inside", "under", "mark", "note", "sticker", "name", "the", "and", "has", "have", "from", "that", "this", "engraved", "initials"}
    secret_tokens = [t for t in re.findall(r"[a-z0-9-]{2,}", private_detail.lower()) if t not in stop]
    lower = prompt.lower()
    return any(tok in lower for tok in secret_tokens)


def generate_verification_questions(
    cfg: Settings,
    item_name: str,
    summary: str,
    private_detail: str,
) -> tuple[list[dict[str, str]], str]:
    fallback = [
        {
            "id": "q1",
            "prompt": f"What specific hidden mark, engraving, sticker, or inside detail identifies your {item_name}?",
        }
    ]
    if not cfg.gemini_ready or not private_detail.strip():
        return fallback, "deterministic_fallback"
    try:
        prompt = (
            "Write 1 or 2 neutral ownership verification questions for a claimant of a lost item. "
            "CRITICAL: Never reveal, hint at, or repeat words from the withheld private proof below. "
            "Never ask for passwords, PINs, or government ID numbers.\n"
            f"Public item: {item_name}\nPublic summary: {summary}\nWithheld finder proof (do not reveal): {private_detail}"
        )
        parsed, actual_model = _generate_json(cfg, prompt, QuestionSchema, 0.2)
        safe = [q.strip() for q in parsed.questions if q.strip() and not _contains_secret_leak(q, private_detail)]
        if not safe:
            return fallback, "deterministic_fallback"
        return [{"id": f"q{i+1}", "prompt": q} for i, q in enumerate(safe[:2])], f"gemini:{actual_model}"
    except Exception:
        return fallback, "deterministic_fallback"


def assess_claim_answers(
    cfg: Settings,
    questions: list[dict[str, str]],
    answers: list[dict[str, str]],
    private_detail: str,
) -> dict[str, object]:
    combined_answer = " ".join(a.get("text", "") for a in answers).strip()
    if not combined_answer:
        return {
            "recommendation": "uncertain",
            "confidence": 0.0,
            "summary": "No identifying answer provided.",
            "mode": "deterministic_fallback",
        }
    if cfg.gemini_ready and private_detail.strip():
        try:
            prompt = (
                "Compare the claimant's answers against the withheld finder proof for a human reviewer. "
                "Output a conservative recommendation (consistent, uncertain, mismatch) and short neutral summary.\n"
                f"Withheld finder proof: {private_detail}\n"
                f"Questions: {questions}\n"
                f"Claimant answers: {answers}"
            )
            parsed, actual_model = _generate_json(cfg, prompt, AssessmentSchema, 0.1)
            return {
                "recommendation": parsed.recommendation,
                "confidence": parsed.confidence,
                "summary": parsed.summary,
                "mode": f"gemini:{actual_model}",
            }
        except Exception:
            pass
    # Conservative deterministic overlap check
    if not private_detail.strip():
        return {
            "recommendation": "uncertain",
            "confidence": 0.4,
            "summary": "No withheld finder proof recorded; requires human review.",
            "mode": "deterministic_fallback",
        }
    secret_words = set(re.findall(r"[a-z0-9]{3,}", private_detail.lower()))
    answer_words = set(re.findall(r"[a-z0-9]{3,}", combined_answer.lower()))
    overlap = len(secret_words & answer_words) / max(len(secret_words), 1)
    if overlap >= 0.45:
        rec, conf, summary = "consistent", min(0.95, 0.55 + overlap * 0.4), "Claimant response overlaps withheld item evidence."
    elif overlap >= 0.15:
        rec, conf, summary = "uncertain", 0.5, "Partial overlap with withheld evidence; human verification required."
    else:
        rec, conf, summary = "mismatch", 0.2, "Claimant response did not match withheld item details."
    return {"recommendation": rec, "confidence": round(conf, 2), "summary": summary, "mode": "deterministic_fallback"}
