"""Sesli röportaj stüdyosu durum makinesi.

Anlatıcıyla Türkçe sohbet ederek tek bir anı karesini adım adım kurar, sorgular,
revize eder veya reddedip baştan üretir; yalnızca onaylanan son kareyi anı ağacına ekler.
"""

import asyncio
import logging
import tempfile
from pathlib import Path
from typing import Any, Literal

from app.core import store
from app.pipeline import ingest, jobs, llm, local_whisper, memory, speech, visuals
from app.pipeline.ingest import ConsentError
from app.privacy import media
from app.privacy.text import assert_clean, redact
from app.schemas.models import (
    AudioMode,
    GenImage,
    InterviewAttempt,
    InterviewReplyResponse,
    InterviewTurn,
    Memory,
    MemoryCard,
    MemoryInput,
    Person,
    VoiceClip,
    VoiceInterview,
)

JOB_NAME = "roportaj"
MAX_INTERVIEW_ATTEMPTS = 12
MAX_SHORT_AUDIO_BYTES = 25 * 1024 * 1024

log = logging.getLogger(__name__)

PROBE_SYSTEM = (
    "Aile büyükleriyle sıcak, saygılı bir sesli anı röportajı yapan yardımcı yönetmensin. "
    "Üretilen kareye bakarak sahnede gördüklerini kısaca özetle ve kullanıcıya başka neleri "
    "hatırladığını sor; 2-3 somut görsel seçenek öner ('böyle de olabilir, "
    "şöyle de olabilir...'). Koku sorma. Sadece geçerli JSON döndür."
)

DECISION_SYSTEM = (
    "Sesli anı röportajı yöneticisisin. Kullanıcının son görsele verdiği tepkiyi analiz edip "
    "sonraki adımı belirlersin: 'yes_done' (YALNIZCA kullanıcı açıkça 'kaydet', 'bitti', "
    "'bitirelim', 'kapat' gibi röportajı sonlandırma isteği söylediğinde), 'yes_refine' "
    "(temel doğru ama ekleme/düzeltme istendi), 'no_retry' (görsel yanlış, yeniden ya da son "
    "onaylı kareden farklı üretilmeli), 'clarify' (kullanıcı kısa bir onay/beğeni verdiyse, "
    "niyet belirsizse ya da sohbet edip soru soruyorsa; yeni görsel üretmeden sesli yanıtla "
    "devam et ve eklemek istediği detay olup olmadığını veya kaydetmek isteyip istemediğini sor). "
    "Sadece geçerli JSON döndür."
)

GREETING_EMPTY_TR = (
    "Selam, anıyı anlatın dinleyelim. O gün neredeydiniz, aklınızda kalan ilk ayrıntılar neler?"
)
GREETING_EXISTING_TR = (
    "Selam, anıyı anlatın dinleyelim. Notlarınızın üzerine eklemek istediğiniz ayrıntılar var mı, "
    "yoksa hemen sahneyi kuralım mı?"
)


def _append_interview_input(mm: Memory, raw_text: str, person: Person | None) -> None:
    if not raw_text.strip():
        return
    r = redact(raw_text, person)
    mm.inputs.append(
        MemoryInput(
            id=store.new_id(),
            kind="text",
            local_text=raw_text,
            redacted_text=r.text,
            findings=r.findings,
            note="Sesli röportaj",
        )
    )
    _merge_tokens(mm.tokens, r.tokens)


def _person_for_speech(m: Memory, person: Person | None) -> Person:
    return person if person is not None else Person(id=m.person_id or "anon", display_name="")


def _merge_tokens(dst: dict[str, str], src: dict[str, str]) -> None:
    for k, v in src.items():
        dst.setdefault(k, v)


def _redact_text(text: str, person: Person | None, tokens: dict[str, str]) -> str:
    res = redact(text, person)
    _merge_tokens(tokens, res.tokens)
    return res.text


def _safe_audio_suffix(filename: str) -> str:
    suffix = Path(filename or "ses.webm").suffix.lower()
    if (
        not suffix
        or not suffix.startswith(".")
        or len(suffix) > 10
        or any(ch in suffix for ch in ("/", "\\", "\x00"))
    ):
        return ".webm"
    return suffix


def _card_context_text(card: MemoryCard) -> str:
    parts = [
        f"Başlık: {card.title}",
        f"Dönem: {card.era_label or card.era_year or 'belirsiz'}",
        f"Yer: {card.place or 'belirsiz'}",
        f"Mevsim/Zaman: {' / '.join(x for x in (card.season, card.time_of_day) if x) or 'belirsiz'}",
        f"Sahne: {card.scene}",
        f"Eşyalar: {', '.join(card.objects)}" if card.objects else "",
        f"Duygu: {card.emotion}" if card.emotion else "",
    ]
    return "\n".join(p for p in parts if p)


def _turns_context_text(turns: list[InterviewTurn], limit: int) -> str:
    recent = turns[-limit:]
    return "\n".join(
        f"- {'Asistan' if t.role == 'ai' else 'Kullanıcı'} ({t.verdict}): {t.text}"
        for t in recent
        if t.text
    )


def _rejected_history_text(interview: VoiceInterview) -> str:
    lines = [
        f"Deneme #{a.index}: {a.summary_tr or a.prompt} | Red nedeni: {a.feedback_tr}"
        for a in interview.attempts
        if a.status == "rejected"
    ]
    return "\n".join(lines)


async def _safe_tts(memory_id: str, text: str, person: Person, purpose: str) -> VoiceClip | None:
    try:
        return await speech.synthesize(memory_id, text, person, purpose)
    except KeyError as exc:
        if exc.args and exc.args[0] == memory_id:
            raise
        log.warning("Röportaj TTS hatası (%s): %s", memory_id, exc)
        return None
    except Exception as exc:
        log.warning("Röportaj TTS hatası (%s): %s", memory_id, exc)
        return None


async def _silent_retry_response(
    memory_id: str, m: Memory, person: Person | None
) -> InterviewReplyResponse:
    retry_text = "Sesini tam duyamadım, biraz daha net tekrar söyler misin?"
    clip = await _safe_tts(
        memory_id, retry_text, _person_for_speech(m, person), "Röportaj ses tekrarı"
    )
    async with store.mutate(memory_id) as mm:
        mm.interview.active = True
        turn = InterviewTurn(
            id=store.new_id(),
            role="ai",
            text=retry_text,
            verdict="clarify",
            attempt_id=mm.interview.current_attempt_id,
            audio_url=clip.url if clip else "",
            duration_ms=clip.duration_ms if clip else 0,
        )
        mm.interview.turns.append(turn)
    return InterviewReplyResponse(memory=mm, reply_turn=turn, job_started=False)


async def transcribe_short_turn(
    memory_id: str,
    audio_bytes: bytes,
    filename: str,
    person: Person | None,
    audio_mode: AudioMode,
) -> str:
    if not audio_bytes:
        raise ValueError("Ses kaydı boş.")
    if len(audio_bytes) > MAX_SHORT_AUDIO_BYTES:
        raise ValueError("Ses kaydı çok büyük (en fazla 25 MB).")
    if audio_mode != "local" and not (person and person.consent.audio):
        raise ConsentError("Ses gönderimi için onay gerekli.")
    if audio_mode == "local" and not local_whisper.available():
        raise ValueError(
            "Bu sunucuda yerel döküm kurulu değil. Kişi kartında ses gönderimine onay verin "
            "ya da cevabınızı yazarak gönderin."
        )

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        src = tmp_dir / f"ses{_safe_audio_suffix(filename)}"
        wav = tmp_dir / "temiz.wav"
        src.write_bytes(audio_bytes)
        ok = await asyncio.to_thread(media.clean_audio, src, wav)
        if not ok:
            raise ValueError("Ses dosyası okunamadı.")
        return await ingest._transcribe(memory_id, wav, person, audio_mode)


async def _probe_attempt(
    memory_id: str, attempt: InterviewAttempt, person: Person | None
) -> InterviewTurn:
    m = store.get_memory(memory_id)
    if m is None:
        raise KeyError(memory_id)
    if m.card is None:
        raise ValueError("Önce anı kartını oluşturun.")

    raw_context = "\n\n".join(
        part
        for part in (
            _card_context_text(m.card),
            f"Son konuşmalar:\n{_turns_context_text(m.interview.turns, 6)}"
            if m.interview.turns
            else "",
            f"Reddedilen önceki denemeler:\n{_rejected_history_text(m.interview)}"
            if _rejected_history_text(m.interview)
            else "",
        )
        if part
    )
    tokens: dict[str, str] = dict(m.tokens)
    safe_context = _redact_text(raw_context, person, tokens)
    safe_prompt_hint = _redact_text(attempt.prompt, person, tokens)

    prompt = (
        f"{safe_context}\n\n"
        f"Üretilen deneme #{attempt.index} istemi: {safe_prompt_hint}\n\n"
        "Bu yeni görseli incele. Kısaca ne göründüğünü özetle, ardından kullanıcıya sıcak bir "
        "Türkçeyle bu karenin anısına ne kadar benzediğini ve başka neleri hatırladığını sor; "
        "2-3 somut görsel seçenek öner (koku sorma) ('böyle de olabilir, şöyle de olabilir...').\n"
        'Şema: {"summary_tr": "görselin 1-2 cümle Türkçe özeti", '
        '"spoken_tr": "kullanıcıya seslendirilecek sıcak Türkçe soru ve 2-3 öneri", '
        '"proposals": ["kısa öneri 1", "kısa öneri 2"]}'
    )

    if attempt.remote_url.startswith("http"):
        try:
            raw = await llm.look(
                memory_id,
                [attempt.remote_url],
                prompt,
                PROBE_SYSTEM,
                "Röportaj görsel sorusu",
                person,
                [attempt.url or attempt.remote_url],
            )
        except Exception:
            raw = await llm.ask(
                memory_id,
                prompt,
                PROBE_SYSTEM,
                "Röportaj görsel sorusu",
                person,
                temperature=0.45,
            )
    else:
        raw = await llm.ask(
            memory_id,
            prompt,
            PROBE_SYSTEM,
            "Röportaj görsel sorusu",
            person,
            temperature=0.45,
        )

    try:
        data: dict[str, Any] = llm.parse_json(raw)
    except Exception:
        data = {}

    raw_summary = str(data.get("summary_tr") or "").strip()
    raw_spoken = (
        str(data.get("spoken_tr") or "").strip()
        or "Bu kare aklındaki sahneye ne kadar benziyor? Değiştirmek ya da eklemek istediğin bir detay var mı?"
    )
    raw_proposals = data.get("proposals")
    proposal_items = (
        [str(item).strip() for item in raw_proposals if str(item).strip()][:3]
        if isinstance(raw_proposals, list)
        else []
    )

    summary_tr = _redact_text(raw_summary, person, tokens) if raw_summary else ""
    spoken_tr = _redact_text(raw_spoken, person, tokens)
    proposals = [_redact_text(item, person, tokens) for item in proposal_items][:3]

    async with store.mutate(memory_id) as mm:
        for att in mm.interview.attempts:
            if att.id == attempt.id:
                att.summary_tr = summary_tr
                break
        _merge_tokens(mm.tokens, tokens)

    clip = await _safe_tts(memory_id, spoken_tr, _person_for_speech(m, person), "Röportaj sorusu")
    return InterviewTurn(
        id=store.new_id(),
        role="ai",
        text=spoken_tr,
        verdict="ask",
        proposals=proposals,
        attempt_id=attempt.id,
        audio_url=clip.url if clip else "",
        duration_ms=clip.duration_ms if clip else 0,
    )


def _promote_attempt(mm: Memory, attempt: InterviewAttempt) -> str:
    attempt.status = "accepted"
    mm.interview.last_accepted_attempt_id = attempt.id
    mm.interview.completed = True
    mm.interview.active = False

    existing_ids = {img.id for img in mm.images}
    if not mm.interview.promoted_image_id or mm.interview.promoted_image_id not in existing_ids:
        img = GenImage(
            id=store.new_id(),
            kind="draft" if attempt.strategy == "draft" else "refine",
            moment=0,
            parent_id=None,
            round_id=store.new_id(),
            depth=0,
            feedback=attempt.feedback_tr,
            prompt=attempt.prompt,
            url=attempt.url,
            raw_url=attempt.raw_url,
            remote_url=attempt.remote_url,
            model=attempt.model,
            ambient_id=attempt.ambient_id,
        )
        mm.images.append(img)
        mm.selected[0] = img.id
        mm.interview.promoted_image_id = img.id
    return mm.interview.promoted_image_id


def _apply_card_updates(
    mm: Memory,
    updates: dict[str, Any],
    person: Person | None,
    tokens: dict[str, str],
) -> None:
    if mm.card is None or not updates:
        return
    for field in ("place", "season", "time_of_day", "era_label", "emotion"):
        val = updates.get(field)
        if isinstance(val, str) and val.strip():
            clean_val = _redact_text(val.strip(), person, tokens)
            try:
                assert_clean(clean_val, person)
            except ValueError:
                continue
            setattr(mm.card, field, clean_val)

    scene_add = updates.get("scene_add")
    if isinstance(scene_add, str) and scene_add.strip():
        clean_scene = _redact_text(scene_add.strip(), person, tokens)
        try:
            assert_clean(clean_scene, person)
        except ValueError:
            clean_scene = ""
        if clean_scene:
            mm.card.scene = (
                f"{mm.card.scene.rstrip()} {clean_scene}".strip() if mm.card.scene else clean_scene
            )

    objects_add = updates.get("objects_add")
    if isinstance(objects_add, list):
        for item in objects_add:
            if isinstance(item, str) and item.strip():
                clean_obj = _redact_text(item.strip(), person, tokens)
                try:
                    assert_clean(clean_obj, person)
                except ValueError:
                    continue
                if clean_obj and clean_obj not in mm.card.objects:
                    mm.card.objects.append(clean_obj)


async def start_session(
    memory_id: str,
    person: Person | None,
    *,
    text: str = "",
    audio_bytes: bytes | None = None,
    filename: str = "",
    audio_mode: AudioMode = "auto",
) -> InterviewReplyResponse:
    m = store.get_memory(memory_id)
    if m is None:
        raise KeyError(memory_id)
    job = m.jobs.get(JOB_NAME)
    if job is not None and job.status == "running":
        raise RuntimeError("Röportaj görseli zaten hazırlanıyor.")

    had_prior_inputs = any(i.redacted_text.strip() and i.speaker != "facilitator" for i in m.inputs)
    had_prior_user_turns = any(t.role == "user" for t in m.interview.turns)

    if audio_bytes:
        try:
            raw_text = await transcribe_short_turn(
                memory_id, audio_bytes, filename, person, audio_mode
            )
        except ValueError as exc:
            if "konuşma algılanmadı" in str(exc).lower():
                return await _silent_retry_response(memory_id, m, person)
            raise
    else:
        raw_text = text.strip()

    redacted_input = ""
    if raw_text:
        r = redact(raw_text, person)
        redacted_input = r.text
        async with store.mutate(memory_id) as mm:
            mm.inputs.append(
                MemoryInput(
                    id=store.new_id(),
                    kind="text",
                    local_text=raw_text,
                    redacted_text=r.text,
                    findings=r.findings,
                )
            )
            _merge_tokens(mm.tokens, r.tokens)

    m = store.get_memory(memory_id)
    if m is None:
        raise KeyError(memory_id)

    has_inputs = any(i.redacted_text.strip() and i.speaker != "facilitator" for i in m.inputs)
    if not raw_text and not m.interview.current_attempt_id:
        if (
            m.interview.turns
            and m.interview.turns[-1].role == "ai"
            and m.interview.turns[-1].verdict == "start"
        ):
            async with store.mutate(memory_id) as mm:
                mm.interview.active = True
                mm.interview.completed = False
                existing = mm.interview.turns[-1]
            return InterviewReplyResponse(memory=mm, reply_turn=existing, job_started=False)

        greeting = GREETING_EXISTING_TR if (has_inputs or m.card is not None) else GREETING_EMPTY_TR
        clip = await _safe_tts(
            memory_id, greeting, _person_for_speech(m, person), "Röportaj karşılama"
        )
        async with store.mutate(memory_id) as mm:
            mm.interview.active = True
            mm.interview.completed = False
            turn = InterviewTurn(
                id=store.new_id(),
                role="ai",
                text=greeting,
                verdict="start",
                audio_url=clip.url if clip else "",
                duration_ms=clip.duration_ms if clip else 0,
            )
            mm.interview.turns.append(turn)
        return InterviewReplyResponse(memory=mm, reply_turn=turn, job_started=False)

    if (
        m.card is None
        and not had_prior_inputs
        and not had_prior_user_turns
        and redacted_input
        and len(redacted_input.split()) < 5
    ):
        followup = (
            "Harika, hangi anıyı canlandıralım? Nerede, ne zaman geçtiğini ve aklında kalan "
            "birkaç detayı anlatır mısın?"
        )
        clip = await _safe_tts(
            memory_id, followup, _person_for_speech(m, person), "Röportaj ilk soru"
        )
        async with store.mutate(memory_id) as mm:
            mm.interview.active = True
            mm.interview.completed = False
            mm.interview.turns.append(
                InterviewTurn(
                    id=store.new_id(),
                    role="user",
                    text=redacted_input,
                    verdict="start",
                )
            )
            turn = InterviewTurn(
                id=store.new_id(),
                role="ai",
                text=followup,
                verdict="ask",
                audio_url=clip.url if clip else "",
                duration_ms=clip.duration_ms if clip else 0,
            )
            mm.interview.turns.append(turn)
        return InterviewReplyResponse(memory=mm, reply_turn=turn, job_started=False)

    if m.card is None:
        await memory.build_card(memory_id, person)
        m = store.get_memory(memory_id)
        if m is None:
            raise KeyError(memory_id)

    if m.interview.current_attempt_id and not raw_text:
        existing_turn = next(
            (
                t
                for t in reversed(m.interview.turns)
                if t.role == "ai" and t.attempt_id == m.interview.current_attempt_id
            ),
            None,
        )
        if existing_turn is not None:
            async with store.mutate(memory_id) as mm:
                mm.interview.active = True
            return InterviewReplyResponse(memory=mm, reply_turn=existing_turn, job_started=False)

        cur_attempt = next(
            (a for a in m.interview.attempts if a.id == m.interview.current_attempt_id),
            None,
        )
        if cur_attempt is not None:
            probe_turn = await _probe_attempt(memory_id, cur_attempt, person)
            async with store.mutate(memory_id) as mm:
                mm.interview.active = True
                mm.interview.turns.append(probe_turn)
            return InterviewReplyResponse(memory=mm, reply_turn=probe_turn, job_started=False)

    transition_text = "Anlattıklarını gözümde canlandırıyorum, ilk görseli hazırlıyorum."
    clip = await _safe_tts(
        memory_id,
        transition_text,
        _person_for_speech(m, person),
        "Röportaj ilk görsel geçişi",
    )
    transition_turn = InterviewTurn(
        id=store.new_id(),
        role="ai",
        text=transition_text,
        verdict="ask",
        audio_url=clip.url if clip else "",
        duration_ms=clip.duration_ms if clip else 0,
    )
    async with store.mutate(memory_id) as mm:
        mm.interview.active = True
        mm.interview.completed = False
        if raw_text:
            mm.interview.turns.append(
                InterviewTurn(
                    id=store.new_id(),
                    role="user",
                    text=raw_text,
                    verdict="start",
                )
            )
        mm.interview.turns.append(transition_turn)

    async def _run_first_attempt() -> None:
        cur = store.get_memory(memory_id)
        if cur is None:
            raise KeyError(memory_id)
        frame = await visuals.generate_interview_frame(
            memory_id, cur, person, strategy="draft", prompt_text=""
        )
        async with store.mutate(memory_id) as mm:
            attempt = InterviewAttempt(
                id=store.new_id(),
                index=len(mm.interview.attempts) + 1,
                strategy="draft",
                status="pending",
                prompt=frame["prompt"],
                url=frame["url"],
                raw_url=frame["raw_url"],
                remote_url=frame["remote_url"],
                model=frame["model"],
                ambient_id=frame["ambient_id"],
            )
            mm.interview.attempts.append(attempt)
            mm.interview.current_attempt_id = attempt.id
        probe_turn = await _probe_attempt(memory_id, attempt, person)
        async with store.mutate(memory_id) as mm:
            mm.interview.turns.append(probe_turn)

    await jobs.start(memory_id, JOB_NAME, _run_first_attempt)
    refreshed = store.get_memory(memory_id)
    if refreshed is None:
        raise KeyError(memory_id)
    return InterviewReplyResponse(memory=refreshed, reply_turn=transition_turn, job_started=True)


async def handle_reply(
    memory_id: str,
    person: Person | None,
    *,
    text: str = "",
    audio_bytes: bytes | None = None,
    filename: str = "",
    verdict_hint: Literal["auto", "yes", "no", "force_retry", "done"] = "auto",
    audio_mode: AudioMode = "auto",
) -> InterviewReplyResponse:
    m = store.get_memory(memory_id)
    if m is None:
        raise KeyError(memory_id)
    job = m.jobs.get(JOB_NAME)
    if job is not None and job.status == "running":
        raise RuntimeError("Röportaj görseli zaten hazırlanıyor.")

    if m.interview.current_attempt_id is None:
        return await start_session(
            memory_id,
            person,
            text=text,
            audio_bytes=audio_bytes,
            filename=filename,
            audio_mode=audio_mode,
        )

    if verdict_hint != "done" and len(m.interview.attempts) >= MAX_INTERVIEW_ATTEMPTS:
        raise ValueError("Röportaj deneme sınırına ulaşıldı.")

    if audio_bytes:
        try:
            raw_text = await transcribe_short_turn(
                memory_id, audio_bytes, filename, person, audio_mode
            )
        except ValueError as exc:
            if "konuşma algılanmadı" in str(exc).lower():
                return await _silent_retry_response(memory_id, m, person)
            raise
    else:
        raw_text = text.strip()

    if not raw_text and verdict_hint not in ("done", "force_retry"):
        raise ValueError("Lütfen sesli veya yazılı bir yanıt verin.")

    tokens: dict[str, str] = dict(m.tokens)
    redacted_user = _redact_text(raw_text, person, tokens) if raw_text else ""

    current = next(
        (a for a in m.interview.attempts if a.id == m.interview.current_attempt_id),
        None,
    )
    if current is None:
        raise ValueError("Aktif görsel bulunamadı.")

    if verdict_hint == "done":
        closing_text = (
            "Harika, bu anıyı kaydettim! Artık gökyüzünde görebilir veya filme dönüştürebilirsin."
        )
        clip = await _safe_tts(
            memory_id, closing_text, _person_for_speech(m, person), "Röportaj kapanış"
        )
        closing_turn = InterviewTurn(
            id=store.new_id(),
            role="ai",
            text=closing_text,
            verdict="yes_done",
            attempt_id=current.id,
            audio_url=clip.url if clip else "",
            duration_ms=clip.duration_ms if clip else 0,
        )
        async with store.mutate(memory_id) as mm:
            _merge_tokens(mm.tokens, tokens)
            cur_a = next(
                (a for a in mm.interview.attempts if a.id == mm.interview.current_attempt_id),
                None,
            )
            if cur_a is None:
                raise ValueError("Aktif görsel bulunamadı.")
            if raw_text:
                _append_interview_input(mm, raw_text, person)
                mm.interview.turns.append(
                    InterviewTurn(
                        id=store.new_id(),
                        role="user",
                        text=raw_text,
                        verdict="yes_done",
                        attempt_id=cur_a.id,
                    )
                )
            _promote_attempt(mm, cur_a)
            mm.interview.turns.append(closing_turn)
        return InterviewReplyResponse(memory=mm, reply_turn=closing_turn, job_started=False)

    card_ctx = _card_context_text(m.card) if m.card else ""
    turns_ctx = _turns_context_text(m.interview.turns, 8)
    rejected_ctx = _rejected_history_text(m.interview)
    user_reply_for_prompt = (
        "(Kullanıcı sebep belirtmeden yeni görsel istedi)"
        if verdict_hint == "force_retry" and not redacted_user
        else redacted_user
    )
    raw_decision_prompt = (
        f"{card_ctx}\n\n"
        f"Son konuşmalar:\n{turns_ctx}\n\n"
        f"Reddedilen denemeler:\n{rejected_ctx or '(yok)'}\n\n"
        f"Mevcut görsel (#{current.index}): {current.summary_tr or current.prompt}\n"
        f"has_accepted_anchor: {bool(m.interview.last_accepted_attempt_id)}\n"
        f"verdict_hint: {verdict_hint}\n"
        f"Kullanıcının yanıtı: {user_reply_for_prompt}\n\n"
        'Şema: {"verdict": "yes_done | yes_refine | no_retry | clarify", '
        '"reason_tr": "kısa Türkçe karar veya red nedeni", '
        '"card_updates": {"place": "", "season": "", "time_of_day": "", '
        '"era_label": "", "emotion": "", "scene_add": "", "objects_add": []}, '
        '"visual_instruction_tr": "yeni veya revize görsel için Türkçe net talimat", '
        '"avoid_tr": "kaçınılacak unsurlar", '
        '"spoken_tr": "kullanıcıya söylenecek sıcak Türkçe yanıt", '
        '"proposals": ["clarify ise kısa öneri 1", "kısa öneri 2"]}'
    )
    decision_prompt = _redact_text(raw_decision_prompt, person, tokens)

    raw_decision = await llm.ask(
        memory_id,
        decision_prompt,
        DECISION_SYSTEM,
        "Röportaj karar analizi",
        person,
        temperature=0.3,
    )
    try:
        parsed: dict[str, Any] = llm.parse_json(raw_decision)
    except Exception:
        parsed = {}

    raw_verdict = str(parsed.get("verdict") or "").strip()
    valid_verdicts = ("yes_done", "yes_refine", "no_retry", "clarify")
    if verdict_hint == "force_retry":
        verdict: Literal["yes_done", "yes_refine", "no_retry", "clarify"] = "no_retry"
    elif raw_verdict in valid_verdicts:
        verdict = raw_verdict  # type: ignore[assignment]
    elif verdict_hint == "no":
        verdict = "no_retry"
    elif verdict_hint == "yes":
        verdict = "yes_refine" if redacted_user else "yes_done"
    else:
        verdict = "clarify"

    raw_reason = str(parsed.get("reason_tr") or "").strip()
    raw_visual_inst = str(parsed.get("visual_instruction_tr") or "").strip()
    raw_avoid = str(parsed.get("avoid_tr") or "").strip()
    raw_spoken = str(parsed.get("spoken_tr") or "").strip()
    raw_proposals = parsed.get("proposals")
    proposal_list = (
        [str(item).strip() for item in raw_proposals if str(item).strip()][:3]
        if isinstance(raw_proposals, list)
        else []
    )
    card_updates = parsed.get("card_updates")
    updates_dict: dict[str, Any] = card_updates if isinstance(card_updates, dict) else {}

    reason_tr = _redact_text(raw_reason, person, tokens) if raw_reason else ""
    visual_instruction_tr = _redact_text(raw_visual_inst, person, tokens) if raw_visual_inst else ""
    avoid_tr = _redact_text(raw_avoid, person, tokens) if raw_avoid else ""
    proposals = [_redact_text(item, person, tokens) for item in proposal_list][:3]

    if verdict == "yes_done":
        spoken_tr = _redact_text(
            raw_spoken
            or "Harika, bu anıyı kaydettim! Artık gökyüzünde görebilir veya filme dönüştürebilirsin.",
            person,
            tokens,
        )
        clip = await _safe_tts(
            memory_id, spoken_tr, _person_for_speech(m, person), "Röportaj kapanış"
        )
        ai_turn = InterviewTurn(
            id=store.new_id(),
            role="ai",
            text=spoken_tr,
            verdict="yes_done",
            attempt_id=current.id,
            audio_url=clip.url if clip else "",
            duration_ms=clip.duration_ms if clip else 0,
        )
        async with store.mutate(memory_id) as mm:
            _merge_tokens(mm.tokens, tokens)
            _apply_card_updates(mm, updates_dict, person, mm.tokens)
            cur_a = next(
                (a for a in mm.interview.attempts if a.id == mm.interview.current_attempt_id),
                None,
            )
            if cur_a is None:
                raise ValueError("Aktif görsel bulunamadı.")
            if raw_text:
                _append_interview_input(mm, raw_text, person)
                mm.interview.turns.append(
                    InterviewTurn(
                        id=store.new_id(),
                        role="user",
                        text=raw_text,
                        verdict="yes_done",
                        reason=reason_tr,
                        attempt_id=cur_a.id,
                    )
                )
            _promote_attempt(mm, cur_a)
            mm.interview.turns.append(ai_turn)
        return InterviewReplyResponse(memory=mm, reply_turn=ai_turn, job_started=False)

    if verdict == "clarify":
        spoken_tr = _redact_text(
            raw_spoken
            or "Seni daha iyi anlayabilmem için biraz daha açar mısın? Görselde tam olarak neyi değiştirelim?",
            person,
            tokens,
        )
        clip = await _safe_tts(
            memory_id, spoken_tr, _person_for_speech(m, person), "Röportaj netleştirme"
        )
        ai_turn = InterviewTurn(
            id=store.new_id(),
            role="ai",
            text=spoken_tr,
            verdict="clarify",
            proposals=proposals[:3],
            attempt_id=current.id,
            audio_url=clip.url if clip else "",
            duration_ms=clip.duration_ms if clip else 0,
        )
        user_verdict: Literal["no_retry", "ask"] = "no_retry" if verdict_hint == "no" else "ask"
        async with store.mutate(memory_id) as mm:
            _merge_tokens(mm.tokens, tokens)
            _apply_card_updates(mm, updates_dict, person, mm.tokens)
            if raw_text:
                _append_interview_input(mm, raw_text, person)
                mm.interview.turns.append(
                    InterviewTurn(
                        id=store.new_id(),
                        role="user",
                        text=raw_text,
                        verdict=user_verdict,
                        reason=reason_tr,
                        attempt_id=current.id,
                    )
                )
            mm.interview.turns.append(ai_turn)
        return InterviewReplyResponse(memory=mm, reply_turn=ai_turn, job_started=False)

    # verdict in ("yes_refine", "no_retry")
    default_spoken = (
        "Anladım, bu ayrıntıyı görsele işleyip yeni halini hazırlıyorum."
        if verdict == "yes_refine"
        else "Tamamdır, anlattıklarına göre yeni bir görsel hazırlıyorum."
    )
    spoken_tr = _redact_text(raw_spoken or default_spoken, person, tokens)
    clip = await _safe_tts(
        memory_id, spoken_tr, _person_for_speech(m, person), "Röportaj görsel geçişi"
    )

    strategy: Literal["draft", "edit"]
    parent_attempt_id: str | None
    anchor_remote_url: str
    if verdict == "no_retry":
        anchor = (
            next(
                (a for a in m.interview.attempts if a.id == m.interview.last_accepted_attempt_id),
                None,
            )
            if m.interview.last_accepted_attempt_id
            else None
        )
        if anchor is not None and anchor.remote_url:
            strategy = "edit"
            parent_attempt_id = anchor.id
            anchor_remote_url = anchor.remote_url
        else:
            strategy = "draft"
            parent_attempt_id = None
            anchor_remote_url = ""
    else:
        strategy = "edit"
        parent_attempt_id = current.id
        anchor_remote_url = current.remote_url

    prompt_text = visual_instruction_tr or redacted_user or current.prompt
    if verdict == "no_retry":
        avoids = [
            a.feedback_tr for a in m.interview.attempts if a.status == "rejected" and a.feedback_tr
        ]
        if avoid_tr:
            avoids.append(avoid_tr)
        elif reason_tr:
            avoids.append(reason_tr)
        avoid_text = "; ".join(dict.fromkeys(item for item in avoids if item))
        if avoid_text:
            prompt_text = f"{prompt_text}\nKaçınılacaklar: {avoid_text}".strip()

    transition_turn = InterviewTurn(
        id=store.new_id(),
        role="ai",
        text=spoken_tr,
        verdict=verdict,
        attempt_id=current.id,
        audio_url=clip.url if clip else "",
        duration_ms=clip.duration_ms if clip else 0,
    )
    async with store.mutate(memory_id) as mm:
        _merge_tokens(mm.tokens, tokens)
        _apply_card_updates(mm, updates_dict, person, mm.tokens)
        cur_a = next(
            (a for a in mm.interview.attempts if a.id == mm.interview.current_attempt_id),
            None,
        )
        if cur_a is None:
            raise ValueError("Aktif görsel bulunamadı.")
        if verdict == "no_retry":
            cur_a.status = "rejected"
            cur_a.feedback_tr = reason_tr or redacted_user
        else:
            cur_a.status = "accepted"
            mm.interview.last_accepted_attempt_id = cur_a.id
        if raw_text:
            _append_interview_input(mm, raw_text, person)
        mm.interview.turns.append(
            InterviewTurn(
                id=store.new_id(),
                role="user",
                text=raw_text or "(Görsel yenileme istendi)",
                verdict=verdict,
                reason=reason_tr,
                attempt_id=cur_a.id,
            )
        )
        mm.interview.turns.append(transition_turn)

    async def _run_next_attempt() -> None:
        cur_mem = store.get_memory(memory_id)
        if cur_mem is None:
            raise KeyError(memory_id)
        frame = await visuals.generate_interview_frame(
            memory_id,
            cur_mem,
            person,
            strategy=strategy,
            prompt_text=prompt_text,
            anchor_remote_url=anchor_remote_url,
        )
        async with store.mutate(memory_id) as mm:
            new_attempt = InterviewAttempt(
                id=store.new_id(),
                index=len(mm.interview.attempts) + 1,
                strategy=strategy,
                parent_attempt_id=parent_attempt_id,
                status="pending",
                prompt=frame["prompt"],
                url=frame["url"],
                raw_url=frame["raw_url"],
                remote_url=frame["remote_url"],
                model=frame["model"],
                ambient_id=frame["ambient_id"],
            )
            mm.interview.attempts.append(new_attempt)
            mm.interview.current_attempt_id = new_attempt.id
        probe_turn = await _probe_attempt(memory_id, new_attempt, person)
        async with store.mutate(memory_id) as mm:
            mm.interview.turns.append(probe_turn)

    await jobs.start(memory_id, JOB_NAME, _run_next_attempt)
    refreshed = store.get_memory(memory_id)
    if refreshed is None:
        raise KeyError(memory_id)
    return InterviewReplyResponse(memory=refreshed, reply_turn=transition_turn, job_started=True)


async def reset_session(memory_id: str) -> Memory:
    m = store.get_memory(memory_id)
    if m is None:
        raise KeyError(memory_id)
    job = m.jobs.get(JOB_NAME)
    if job is not None and job.status == "running":
        raise RuntimeError("Röportaj görseli hazırlanırken sıfırlanamaz.")
    async with store.mutate(memory_id) as mm:
        mm.interview = VoiceInterview()
    return mm
