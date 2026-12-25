"""The agent's report to the planners, in English and Arabic.

Step 1 writes it from a fixed template. Step 2 lets the AI head write the
words; the facts still come from here, so a report can never claim a job that
was not planned.

It goes to every active planner (engineers and admins) as an in-app notice,
and to those of them the Telegram bot can reach. A failure to SEND never fails
the run: the plan is already made.
"""

import logging
import re

from app.models import User
from app.utils.roles import PLANNING_ROLES

logger = logging.getLogger(__name__)

REASONS_EN = {
    "waiting_parts": "waiting for parts",
    "week_full": "no room in the week",
    "must_do_no_room": "must-do, but no room",
    "machine_blocked": "machine blocked",
    "held_by_planner": "held by the AI planner",
}
REASONS_AR = {
    "waiting_parts": "بانتظار قطع الغيار",
    "week_full": "لا يوجد متسع في الأسبوع",
    "must_do_no_room": "مطلوب هذا الأسبوع لكن لا يوجد متسع",
    "machine_blocked": "المعدة محجوبة",
    "held_by_planner": "أجّلها المخطِّط الآلي",
}


def _count_by_reason(items):
    counts = {}
    for item in items:
        counts[item.get("reason") or "week_full"] = (
            counts.get(item.get("reason") or "week_full", 0) + 1
        )
    return counts


def weekly_report(week_start, facts):
    """(english, arabic) from the run's facts. Pure."""
    week = week_start.strftime("%d %b %Y")
    left = _count_by_reason(facts.get("left_in_pool", []))
    crewless = facts.get("crewless", 0)

    en = [
        f"AI planner — week of {week}",
        f"Planned {facts['planned']} jobs; {facts['planned'] - crewless} have a crew.",
    ]
    ar = [
        f"المخطِّط الآلي — أسبوع {week}",
        f"تم تخطيط {facts['planned']} عملاً؛ {facts['planned'] - crewless} منها لها فريق.",
    ]

    if facts.get("published"):
        en.append("The plan is published: the crews can see it.")
        ar.append("الخطة منشورة: الفرق تستطيع رؤيتها.")
    elif facts["planned"]:
        en.append(
            "The plan is NOT published (auto-publish is off). Publish it when you are ready."
        )
        ar.append("الخطة غير منشورة (النشر التلقائي مُطفأ). انشرها عندما تكون جاهزاً.")
    else:
        en.append("Nothing could be planned, so nothing was published.")
        ar.append("لم يمكن تخطيط أي عمل، فلم يُنشر شيء.")

    if left:
        en.append(
            "Stayed in the pool: "
            + ", ".join(f"{n} {REASONS_EN.get(r, r)}" for r, n in sorted(left.items()))
            + "."
        )
        ar.append(
            "بقي في قائمة الانتظار: "
            + "، ".join(f"{n} {REASONS_AR.get(r, r)}" for r, n in sorted(left.items()))
            + "."
        )
    if crewless:
        en.append(f"{crewless} planned jobs have NO crew yet — they need a person.")
        ar.append(f"{crewless} أعمال مخطَّطة بلا فريق حتى الآن — تحتاج إلى شخص.")
    if facts.get("parts_stale"):
        en.append("The parts files are old, so no job was held back for parts.")
        ar.append("ملفات قطع الغيار قديمة، لذلك لم يُؤجَّل أي عمل بسبب القطع.")
    if facts.get("kept_by_hand"):
        en.append(
            f"{facts['kept_by_hand']} jobs placed by hand were left exactly where they are."
        )
        ar.append(f"{facts['kept_by_hand']} أعمال وُضعت يدوياً بقيت في مكانها كما هي.")

    for risk in facts.get("fleet_risks") or []:
        en.append(f"FLEET WARNING {risk['date']}: only {risk['left']} {risk['type']} left working "
                  f"(minimum {risk['minimum']}; {risk['planned']} planned for maintenance, "
                  f"{risk['down']} already down). Move one of them.")
        ar.append(f"تحذير الأسطول {risk['date']}: يبقى {risk['left']} فقط من {risk['type']} في العمل "
                  f"(الحد الأدنى {risk['minimum']}؛ {risk['planned']} مخطط لها صيانة، "
                  f"{risk['down']} متوقفة أصلاً). انقل إحداها.")

    seen = (facts.get("head") or {})
    if facts.get("head_used") and seen.get("total") and seen.get("seen", 0) < seen["total"]:
        en.append(f"The AI head read the top {seen['seen']} of {seen['total']} open jobs.")
        ar.append(f"قرأ العقل الآلي أعلى {seen['seen']} من أصل {seen['total']} عملاً مفتوحاً.")

    # Which AI did the work (Ali, 2026-12-12: several AIs). Names come from the
    # code's own list, never from the AI's words.
    from app.services.plan_agent.brain import LABELS

    who = LABELS.get(seen.get("provider") or "", "")
    if who and seen.get("model"):
        who = f"{who}, {seen['model']}"
    if facts.get("head_used") and who:
        for miss in seen.get("skipped") or []:
            name = LABELS.get(miss.get("provider"), "")
            if name:
                worker = LABELS.get(seen.get("provider"), "")
                en.append(f"{name} failed ({miss.get('error')}); {worker} did the work. "
                          "Check its key or model.")
                ar.append(f"فشل {name} ({miss.get('error')})؛ قام {worker} بالعمل. "
                          "افحص مفتاحه أو نموذجه.")
    en.append(
        (f"AI head: on ({who})." if who else "AI head: on.")
        if facts.get("head_used") else "AI head: off (fixed rules only)."
    )
    ar.append(
        (f"العقل الآلي: يعمل ({who})." if who else "العقل الآلي: يعمل.")
        if facts.get("head_used")
        else "العقل الآلي: متوقف (قواعد ثابتة فقط)."
    )
    return "\n".join(en), "\n".join(ar)


def send_to_planners(title_en, body_en, title_ar, body_ar, plan_id=None,
                     telegram_en=None, telegram_ar=None):
    """In-app notice to every active planner + Telegram to those it can reach.

    Ali, 2026-12-11 ("now only app"): the AI's OWN words (its note, its reasons)
    stay in the app. Telegram gets `telegram_en` / `telegram_ar` when given — the
    facts the code wrote, without the AI's free text."""
    from app.services.notification_service import NotificationService

    planners = User.query.filter(
        User.role.in_(PLANNING_ROLES), User.is_active.is_(True)
    ).all()
    for user in planners:
        try:
            NotificationService.create_notification(
                user_id=user.id,
                type="plan_agent",
                title=title_en,
                message=body_en,
                title_ar=title_ar,
                message_ar=body_ar,
                related_type="work_plan",
                related_id=plan_id,
            )
        except Exception:
            logger.warning(
                "plan agent: notice to user %s failed", user.id, exc_info=True
            )

    try:
        from app.services.telegram.ask import recipients
        from app.services.telegram.client import TelegramClient

        client = TelegramClient()
        for user, chat_id in recipients():
            arabic = (getattr(user, "language", None) or "en") == "ar"
            if arabic:
                client.send_message(chat_id, telegram_ar if telegram_ar is not None else body_ar)
            else:
                client.send_message(chat_id, telegram_en if telegram_en is not None else body_en)
    except Exception:
        logger.warning("plan agent: Telegram report failed", exc_info=True)
    return len(planners)


_EMAIL = re.compile(r"\S+@\S+")
# Any host-like word: something, a dot, then 2+ letters (after NFKC, so look-alike
# dots and letters are plain ones). "4.5 h" and "e.g." are not touched.
_HOST = re.compile(r"\S*[\w-]\.[A-Za-z]{2,}\S*")
_SCHEME = re.compile(r"\S*(https?:|www\.)\S*", re.I)
# 7+ digits with ANYTHING but letters between them ("0770/123/4567" is one number).
_DIGITS = re.compile(r"\+?\d(?:[^\w\n]*\d){6,}")
# A dot-like mark (full stop, ideographic full stop) followed by 2+ letters of any script.
_ANY_HOST = re.compile(r"[.\u3002\uFF0E\uFF61][^\W\d_]{2,}")
# Disguised dots: "evil[.]com", "evil(.)com", "evil dot com".
_FAKE_DOT = re.compile(r"\s*(\[\.\]|\(\.\)|\{\.\}|\s+dot\s+)\s*", re.I)


def known_order_numbers(plan=None):
    """The SAP order numbers an AI note may name: this plan's jobs + the pool."""
    from app.models import SAPWorkOrder

    numbers = {o for (o,) in SAPWorkOrder.query.with_entities(SAPWorkOrder.order_number)
               .filter(SAPWorkOrder.status == "pending").all() if o}
    if plan is not None:
        numbers |= {j.sap_order_number for d in plan.days for j in d.jobs if j.sap_order_number}
        # The plan's own days may be named ("2026-12-14"): only those, never a date by shape.
        numbers |= {d.date.strftime("%Y%m%d") for d in plan.days}
    return {str(n) for n in numbers}


def clean_ai_text(text, limit=400, allowed_numbers=()):
    """AI-written words before they reach a person (security review, 2026-12-11).

    Job texts are typed by many people and the model reads them, so a text could
    steer it into writing a link, an address or a number to call into its note —
    which then lands in planners' notifications and Telegram. Every link-like or
    address-like word goes; a run of digits stays ONLY when it is a real SAP
    order number of this plan or the pool (`allowed_numbers`) — never by shape,
    because a phone number has the same shape. "+..." and "00..." always go.
    """
    import unicodedata

    if not text:
        return ""
    allowed = {str(n) for n in allowed_numbers}
    text = unicodedata.normalize("NFKC", str(text))
    text = " ".join(text.split())  # one line first: a number cannot hide across a line break
    text = _FAKE_DOT.sub(".", text)
    text = _EMAIL.sub("[address removed]", text)
    text = _SCHEME.sub("[link removed]", text)
    text = _HOST.sub("[link removed]", text)

    def number(match):
        raw = match.group(0)
        bare = raw.strip()
        digits = re.sub(r"\D", "", bare)
        if bare.startswith(("+", "00")):
            return "[number removed]"
        if digits in allowed:  # a known order, or a day of this plan (see known_order_numbers)
            return raw
        return "[number removed]"

    text = _DIGITS.sub(number, text)
    # Allowlist pass, word by word (security review #5): the patterns above are a
    # deny-list and each round found a new disguise. Whatever survived them, a word
    # is dropped if it still holds 7+ digits in total (letters between them too)
    # and is not exactly a known number, or a dot-like mark followed by letters of
    # ANY script (a host name in Arabic or with an ideographic dot).
    words = []
    for word in text.split():
        digits = re.sub(r"\D", "", word)
        if len(digits) >= 7 and not (digits in allowed and "+" not in word
                                     and not word.lstrip("([{").startswith("00")):
            words.append("[number removed]")
        elif _ANY_HOST.search(word):
            words.append("[link removed]")
        else:
            words.append(word)
    return " ".join(words)[:limit]
