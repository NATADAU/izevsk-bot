#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import json
import os
import logging
from datetime import datetime
from pathlib import Path

import pytz
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes,
)

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ── CONFIG ────────────────────────────────────────────────────────────────────
TOKEN    = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_ID"])
DATA_FILE = Path(os.environ.get("DATA_FILE", "schedule.json"))
TZ = pytz.timezone("Europe/Moscow")

# ── DATA ──────────────────────────────────────────────────────────────────────
def load() -> dict:
    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)

def save(data: dict) -> None:
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ── HELPERS ───────────────────────────────────────────────────────────────────
def is_admin(uid: int) -> bool:
    return uid == ADMIN_ID

TYPE_ICON = {"transport": "🚌", "session": "📋", "break": "☕",
             "flight": "✈️", "warn": "⚠️"}

def fmt_event(ev: dict) -> str:
    icon = TYPE_ICON.get(ev.get("type", "session"), "•")
    text = f"{icon} <b>{ev['time']}</b> — {ev['title']}"
    if ev.get("speakers_clp"):
        text += f"\n      <i>🎤 {ev['speakers_clp']}</i>"
    return text

def main_kb(uid: int) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("📅 Расписание по дням", callback_data="sched")],
        [
            InlineKeyboardButton("👥 Делегация",  callback_data="delegates"),
            InlineKeyboardButton("📞 Контакты",   callback_data="contacts"),
        ],
        [
            InlineKeyboardButton("✈️ Рейсы",       callback_data="flights"),
            InlineKeyboardButton("🏨 Отель",        callback_data="hotel"),
        ],
        [InlineKeyboardButton("🔔 Напоминания",   callback_data="reminders")],
    ]
    if is_admin(uid):
        rows.append([InlineKeyboardButton("⚙️ Редактировать расписание", callback_data="admin")])
    return InlineKeyboardMarkup(rows)

def back(to: str = "main") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data=to)]])

# ── /start ────────────────────────────────────────────────────────────────────
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    d = load()
    t = d["trip"]
    await update.message.reply_text(
        f"✈️ <b>{t['title']}</b>\n"
        f"<i>{t['subtitle']}</i>\n\n"
        f"📅 {t['dates']}\n"
        f"📍 {t['city']}\n\n"
        "Выберите раздел:",
        parse_mode="HTML",
        reply_markup=main_kb(update.effective_user.id),
    )

# ── CALLBACK ROUTER ───────────────────────────────────────────────────────────
async def on_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await q.answer()
    data = q.data
    uid  = q.from_user.id

    # ── main menu ──
    if data == "main":
        d = load()
        t = d["trip"]
        await q.edit_message_text(
            f"✈️ <b>{t['title']}</b>\n<i>{t['subtitle']}</i>\n\n"
            f"📅 {t['dates']} · 📍 {t['city']}\n\nВыберите раздел:",
            parse_mode="HTML", reply_markup=main_kb(uid),
        )

    # ── schedule: day list ──
    elif data == "sched":
        d = load()
        kb = [[InlineKeyboardButton(day["label"], callback_data=f"day_{i}")]
              for i, day in enumerate(d["days"])]
        kb.append([InlineKeyboardButton("◀️ Назад", callback_data="main")])
        await q.edit_message_text(
            "📅 <b>Расписание поездки</b>\n\nВыберите день:",
            parse_mode="HTML", reply_markup=InlineKeyboardMarkup(kb),
        )

    # ── schedule: single day ──
    elif data.startswith("day_"):
        idx = int(data[4:])
        d = load()
        day = d["days"][idx]
        lines = [f"📅 <b>{day['label']}</b>", f"📍 <i>{day['location']}</i>\n"]
        for ev in day["events"]:
            lines.append(fmt_event(ev))
        kb = [
            [InlineKeyboardButton("◀️ К дням",       callback_data="sched")],
            [InlineKeyboardButton("🏠 Главное меню", callback_data="main")],
        ]
        await q.edit_message_text(
            "\n".join(lines), parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(kb),
        )

    # ── delegates ──
    elif data == "delegates":
        d = load()
        lines = ["👥 <b>Делегация ЦЛП</b>\n"]
        for i, dl in enumerate(d["delegates"], 1):
            lines.append(f"<b>{i}. {dl['name']}</b>")
            lines.append(f"   <i>{dl['role']}</i>\n")
        await q.edit_message_text(
            "\n".join(lines), parse_mode="HTML", reply_markup=back("main"),
        )

    # ── contacts ──
    elif data == "contacts":
        d = load()
        lines = ["📞 <b>Контакты организаторов</b>\n"]
        for c in d["contacts"]:
            lines.append(f"<b>{c['name']}</b>")
            lines.append(f"<i>{c['note']}</i>")
            lines.append(f"📱 {c['phone']}\n")
        await q.edit_message_text(
            "\n".join(lines), parse_mode="HTML", reply_markup=back("main"),
        )

    # ── flights ──
    elif data == "flights":
        d = load()["trip"]
        ft, fb = d["flight_there"], d["flight_back"]
        await q.edit_message_text(
            f"✈️ <b>Рейсы</b>\n\n"
            f"<b>▶ Москва → Ижевск</b>\n"
            f"Рейс: <code>{ft['flight']}</code> · {ft['date']}\n"
            f"🛫 Вылет: <b>{ft['departs']}</b>  {ft['airport_from']}\n"
            f"🛬 Прилёт: <b>{ft['arrives']}</b>  {ft['airport_to']}\n"
            f"⚠️ Конец посадки: <b>{ft['boarding_deadline']}</b>\n"
            f"🎒 Багаж: {ft['baggage']}\n\n"
            f"<b>◀ Ижевск → Москва</b>\n"
            f"Рейс: <code>{fb['flight']}</code> · {fb['date']}\n"
            f"🛫 Вылет: <b>{fb['departs']}</b>  {fb['airport_from']}\n"
            f"🛬 Прилёт: <b>{fb['arrives']}</b>  {fb['airport_to']}\n"
            f"⚠️ Конец посадки: <b>{fb['boarding_deadline']}</b>\n"
            f"🎒 Багаж: {fb['baggage']}",
            parse_mode="HTML", reply_markup=back("main"),
        )

    # ── hotel ──
    elif data == "hotel":
        d = load()["trip"]
        await q.edit_message_text(
            f"🏨 <b>Отель</b>\n\n"
            f"<b>{d['hotel']}</b>\n"
            f"📍 {d['hotel_address']}\n"
            f"📞 {d['hotel_phone']}",
            parse_mode="HTML", reply_markup=back("main"),
        )

    # ── reminders ──
    elif data == "reminders":
        subs = ctx.bot_data.setdefault("subscribers", set())
        subscribed = str(uid) in subs
        if subscribed:
            kb = InlineKeyboardMarkup([
                [InlineKeyboardButton("🔕 Отписаться", callback_data="rem_off")],
                [InlineKeyboardButton("◀️ Назад",      callback_data="main")],
            ])
            text = "🔔 Вы <b>подписаны</b> на напоминания.\n\nВы получите уведомление перед каждым важным событием."
        else:
            kb = InlineKeyboardMarkup([
                [InlineKeyboardButton("🔔 Подписаться", callback_data="rem_on")],
                [InlineKeyboardButton("◀️ Назад",       callback_data="main")],
            ])
            text = "🔕 Вы <b>не подписаны</b> на напоминания."
        await q.edit_message_text(text, parse_mode="HTML", reply_markup=kb)

    elif data == "rem_on":
        ctx.bot_data.setdefault("subscribers", set()).add(str(uid))
        await q.edit_message_text(
            "✅ <b>Подписка оформлена!</b>\n\nВы будете получать напоминания перед важными событиями поездки.",
            parse_mode="HTML", reply_markup=back("main"),
        )

    elif data == "rem_off":
        ctx.bot_data.setdefault("subscribers", set()).discard(str(uid))
        await q.edit_message_text(
            "❌ Вы отписались от напоминаний.",
            parse_mode="HTML", reply_markup=back("main"),
        )

    # ── ADMIN: day list ──
    elif data == "admin" and is_admin(uid):
        d = load()
        kb = [[InlineKeyboardButton(day["label"], callback_data=f"adm_day_{i}")]
              for i, day in enumerate(d["days"])]
        kb.append([InlineKeyboardButton("📢 Рассылка всем", callback_data="adm_broadcast")])
        kb.append([InlineKeyboardButton("◀️ Назад", callback_data="main")])
        await q.edit_message_text(
            "⚙️ <b>Редактирование расписания</b>\n\nВыберите день:",
            parse_mode="HTML", reply_markup=InlineKeyboardMarkup(kb),
        )

    # ── ADMIN: events in a day ──
    elif data.startswith("adm_day_") and is_admin(uid):
        idx = int(data[8:])
        d = load()
        day = d["days"][idx]
        kb = []
        for i, ev in enumerate(day["events"]):
            label = f"{ev['time']}  {ev['title'][:28]}{'…' if len(ev['title'])>28 else ''}"
            kb.append([InlineKeyboardButton(label, callback_data=f"adm_ev_{idx}_{i}")])
        kb.append([InlineKeyboardButton("➕ Добавить событие", callback_data=f"adm_add_{idx}")])
        kb.append([InlineKeyboardButton("◀️ К дням", callback_data="admin")])
        await q.edit_message_text(
            f"⚙️ <b>{day['label']}</b>\n\nВыберите событие:",
            parse_mode="HTML", reply_markup=InlineKeyboardMarkup(kb),
        )

    # ── ADMIN: single event options ──
    elif data.startswith("adm_ev_") and is_admin(uid):
        _, _, di, ei = data.split("_")
        di, ei = int(di), int(ei)
        d = load()
        ev = d["days"][di]["events"][ei]
        text = (
            f"✏️ <b>Событие</b>\n\n"
            f"⏰ Время: <code>{ev['time']}</code>\n"
            f"📋 Название: {ev['title']}\n"
            f"👤 Спикеры: {ev.get('speakers_clp') or '—'}"
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("⏰ Время",    callback_data=f"adm_fld_{di}_{ei}_time"),
             InlineKeyboardButton("📋 Название", callback_data=f"adm_fld_{di}_{ei}_title")],
            [InlineKeyboardButton("👤 Спикеры",  callback_data=f"adm_fld_{di}_{ei}_speakers_clp")],
            [InlineKeyboardButton("🗑 Удалить",   callback_data=f"adm_del_{di}_{ei}")],
            [InlineKeyboardButton("◀️ Назад",     callback_data=f"adm_day_{di}")],
        ])
        await q.edit_message_text(text, parse_mode="HTML", reply_markup=kb)

    # ── ADMIN: edit field ──
    elif data.startswith("adm_fld_") and is_admin(uid):
        parts = data.split("_")   # adm_fld_di_ei_field
        di, ei, field = int(parts[2]), int(parts[3]), parts[4]
        ctx.user_data["pending_edit"] = {"di": di, "ei": ei, "field": field}
        names = {"time": "время", "title": "название", "speakers_clp": "спикеры"}
        await q.edit_message_text(
            f"✏️ Введите новое значение для поля <b>{names.get(field, field)}</b>:\n"
            f"(или отправьте <code>-</code> чтобы очистить поле)",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("◀️ Отмена", callback_data=f"adm_ev_{di}_{ei}")
            ]]),
        )

    # ── ADMIN: delete event ──
    elif data.startswith("adm_del_") and is_admin(uid):
        _, _, di, ei = data.split("_")
        di, ei = int(di), int(ei)
        d = load()
        removed = d["days"][di]["events"].pop(ei)
        save(d)
        await q.edit_message_text(
            f"🗑 <b>Событие удалено:</b>\n<i>{removed['title']}</i>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("◀️ К дню", callback_data=f"adm_day_{di}")
            ]]),
        )

    # ── ADMIN: add event (start) ──
    elif data.startswith("adm_add_") and is_admin(uid):
        di = int(data[8:])
        ctx.user_data["pending_add"] = {"di": di, "step": "time"}
        await q.edit_message_text(
            f"➕ <b>Новое событие — шаг 1/3</b>\n\nВведите <b>время</b>:\n<code>08:00–09:00</code>",
            parse_mode="HTML",
            reply_markup=back(f"adm_day_{di}"),
        )

    # ── ADMIN: broadcast (start) ──
    elif data == "adm_broadcast" and is_admin(uid):
        ctx.user_data["pending_broadcast"] = True
        await q.edit_message_text(
            "📢 <b>Рассылка</b>\n\nНапишите сообщение — оно будет отправлено всем подписчикам:",
            parse_mode="HTML",
            reply_markup=back("admin"),
        )

# ── TEXT INPUT HANDLER ────────────────────────────────────────────────────────
async def on_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    uid  = update.effective_user.id
    text = update.message.text.strip()

    # ── edit field ──
    if is_admin(uid) and "pending_edit" in ctx.user_data:
        pe = ctx.user_data.pop("pending_edit")
        di, ei, field = pe["di"], pe["ei"], pe["field"]
        d = load()
        d["days"][di]["events"][ei][field] = None if text == "-" else text
        save(d)
        await update.message.reply_text(
            f"✅ Сохранено!\n<b>{field}</b> = <code>{text}</code>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("К событию", callback_data=f"adm_ev_{di}_{ei}")
            ]]),
        )
        return

    # ── add event ──
    if is_admin(uid) and "pending_add" in ctx.user_data:
        pa = ctx.user_data["pending_add"]
        if pa["step"] == "time":
            pa["time"] = text
            pa["step"] = "title"
            await update.message.reply_text(
                "➕ <b>Шаг 2/3</b> — Введите <b>название</b> события:",
                parse_mode="HTML",
            )
        elif pa["step"] == "title":
            pa["title"] = text
            pa["step"] = "speaker"
            await update.message.reply_text(
                "➕ <b>Шаг 3/3</b> — Введите <b>спикеров</b> (или <code>-</code> если нет):",
                parse_mode="HTML",
            )
        elif pa["step"] == "speaker":
            ctx.user_data.pop("pending_add")
            d = load()
            new_ev = {
                "time":         pa["time"],
                "title":        pa["title"],
                "type":         "session",
                "speakers_clp": None if text == "-" else text,
            }
            d["days"][pa["di"]]["events"].append(new_ev)
            save(d)
            await update.message.reply_text(
                f"✅ <b>Событие добавлено!</b>\n"
                f"⏰ {pa['time']} — {pa['title']}",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("◀️ К дню", callback_data=f"adm_day_{pa['di']}")
                ]]),
            )
        return

    # ── broadcast ──
    if is_admin(uid) and ctx.user_data.pop("pending_broadcast", False):
        subs = ctx.bot_data.get("subscribers", set())
        count = 0
        for sid in subs:
            try:
                await ctx.bot.send_message(chat_id=int(sid), text=f"📢 {text}")
                count += 1
            except Exception as e:
                logger.warning(f"Broadcast to {sid} failed: {e}")
        await update.message.reply_text(
            f"✅ Сообщение отправлено {count} подписчикам.",
            reply_markup=back("admin"),
        )
        return

# ── REMINDER JOBS ─────────────────────────────────────────────────────────────
async def _send_reminder(ctx: ContextTypes.DEFAULT_TYPE) -> None:
    subs = ctx.bot_data.get("subscribers", set())
    msg  = ctx.job.data
    for sid in list(subs):
        try:
            await ctx.bot.send_message(chat_id=int(sid), text=msg, parse_mode="HTML")
        except Exception as e:
            logger.warning(f"Reminder to {sid}: {e}")

REMINDERS = [
    # 26 мая — отъезд
    ("2026-05-26 16:00", "⏰ <b>Напоминание</b>\nЧерез час выезд в Шереметьево!\n🕔 17:00 выезд · ✈️ 19:05 вылет SU 6885"),
    ("2026-05-26 17:30", "⚠️ <b>Вылет через 1.5 ч!</b>\n✈️ SU 6885 · Москва SVO → Ижевск IJK\n⏰ 19:05 · ⚠️ Посадка до 18:45"),
    # 27 мая — день 1
    ("2026-05-27 07:30", "🌅 <b>День 1 — Ижевск!</b>\n🚌 08:00 трансфер в Дом Дружбы народов\n📋 09:00 Пленарная сессия"),
    # 27 мая вечер — напоминание о раннем выезде завтра
    ("2026-05-27 21:00", "🌙 <b>Завтра ранний выезд!</b>\n🚌 07:00 — трансфер в Сарапул (~150 км)\nНе опоздайте! Поставьте будильник."),
    # 28 мая — день 2
    ("2026-05-28 06:30", "⏰ Через 30 мин трансфер!\n🚌 07:00 — выезд в <b>Сарапул</b>"),
    # 28 мая вечер
    ("2026-05-28 21:00", "🌙 <b>Завтра: День 3 — Воткинск</b>\n🚌 07:00 выезд\n✈️ Вечером рейс SU 6886 в 22:55\n🧳 Упакуйте вещи заранее!"),
    # 29 мая — день 3
    ("2026-05-29 06:30", "⏰ Через 30 мин трансфер!\n🚌 07:00 — выезд в <b>Воткинск</b>"),
    # 29 мая — вылет
    ("2026-05-29 20:00", "✈️ <b>Сегодня вылет домой!</b>\nРейс <b>SU 6886</b> · 22:55 Ижевск → Москва\n⚠️ Конец посадки: 22:35\n🚕 Выезд из отеля не позднее 21:30"),
    ("2026-05-29 21:15", "🚕 <b>Пора выезжать в аэропорт!</b>\n✈️ SU 6886 вылет в 22:55\n⚠️ Посадка заканчивается в 22:35"),
]

def schedule_reminders(app: Application) -> None:
    now = datetime.now(TZ)
    for dt_str, msg in REMINDERS:
        dt = TZ.localize(datetime.strptime(dt_str, "%Y-%m-%d %H:%M"))
        if dt > now:
            delay = (dt - now).total_seconds()
            app.job_queue.run_once(_send_reminder, when=delay, data=msg)
            logger.info(f"Reminder scheduled: {dt_str}")

# ── MAIN ──────────────────────────────────────────────────────────────────────
def main() -> None:
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    schedule_reminders(app)
    logger.info("Bot started")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
