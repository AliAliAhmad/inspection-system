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

    en.append(
        "AI head: on." if facts.get("head_used") else "AI head: off (fixed rules only)."
    )
    ar.append(
        "العقل الآلي: يعمل."
        if facts.get("head_used")
        else "العقل الآلي: متوقف (قواعد ثابتة فقط)."
    )
    return "\n".join(en), "\n".join(ar)


def send_to_planners(title_en, body_en, title_ar, body_ar, plan_id=None):
    """In-app notice to every active planner + Telegram to those it can reach."""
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
            client.send_message(chat_id, body_ar if arabic else body_en)
    except Exception:
        logger.warning("plan agent: Telegram report failed", exc_info=True)
    return len(planners)


_LINK = re.compile(r"(https?://\S+|www\.\S+|\b[\w.-]+\.(com|net|org|io|iq|me|ly|co)\b\S*)", re.I)
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_PHONE = re.compile(r"(?<!\w)\+?\d[\d\s().-]{6,}\d(?!\w)")
_LONG_ORDER = re.compile(r"^\d{6,14}$")


def clean_ai_text(text, limit=400):
    """AI-written words before they reach a person (security review, 2026-12-11).

    Job texts are typed by many people and the model reads them, so a text could
    steer it into writing a link, an address or a number to call into its note —
    which then lands in planners' notifications and Telegram. Links, e-mail
    addresses and phone-like numbers are removed; SAP order numbers (6-14 digits
    with nothing else) are kept, the yard needs them."""
    if not text:
        return ""
    text = _EMAIL.sub("[address removed]", str(text))  # addresses first: they contain a domain
    text = _LINK.sub("[link removed]", text)
    text = _PHONE.sub(lambda m: m.group(0) if _LONG_ORDER.match(m.group(0).strip())
                      else "[number removed]", text)
    return " ".join(text.split())[:limit]
