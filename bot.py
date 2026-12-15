import logging
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json

import telebot
from telebot import types
from dotenv import load_dotenv

import db

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    raise RuntimeError("Не знайдено BOT_TOKEN. Створи .env на основі .env.example")

# Журнал подій: консоль + файл bot.log
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler("bot.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

bot = telebot.TeleBot(BOT_TOKEN)

MOODS = {
    "happy": ("😊 Радісний", "pop", "поп та танцювальна музика"),
    "sad": ("😔 Сумний", "acoustic", "спокійна акустична музика"),
    "tired": ("😴 Втомлений", "chill", "чил-аут та lo-fi"),
    "angry": ("😤 Роздратований", "calm", "спокійна інструментальна музика"),
    "focused": ("🧠 Потрібна концентрація", "instrumental", "інструментальна музика")
}

FACTS = [
    "Музика може викликати спогади та пов'язані з ними емоції.",
    "Ритмічна музика часто допомагає підтримувати темп під час фізичної активності.",
    "Спокійна музика для багатьох людей створює приємне тло для відпочинку.",
    "Сприйняття музики індивідуальне: одна композиція може викликати різні емоції в різних людей.",
    "Знайомі улюблені пісні можуть покращувати настрій завдяки позитивним асоціаціям."
]

def main_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("🎭 Обрати настрій", callback_data="moods"),
        types.InlineKeyboardButton("🎵 Знайти музику", callback_data="search"),
        types.InlineKeyboardButton("🧠 Вплив музики", callback_data="facts"),
        types.InlineKeyboardButton("📖 Моя історія", callback_data="history")
    )
    return markup

def mood_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=2)
    for key, (label, _, _) in MOODS.items():
        markup.add(types.InlineKeyboardButton(label, callback_data=f"mood:{key}"))
    markup.add(types.InlineKeyboardButton("⬅️ До меню", callback_data="menu"))
    return markup

def search_itunes(term):
    """Пошук композицій через публічний iTunes Search API (без API-ключа)."""
    params = urlencode({
        "term": term,
        "entity": "song",
        "limit": 5,
        "country": "ua"
    })
    url = f"https://itunes.apple.com/search?{params}"
    request = Request(url, headers={"User-Agent": "MusicMoodTelegramBot/1.0"})
    with urlopen(request, timeout=12) as response:
        data = json.loads(response.read().decode("utf-8"))
    return data.get("results", [])

def send_music_results(chat_id, term):
    try:
        tracks = search_itunes(term)
        if not tracks:
            bot.send_message(chat_id, "Нічого не знайшов. Спробуй інший запит.")
            return

        lines = [f"🎧 Результати пошуку: *{term}*"]
        for index, track in enumerate(tracks, start=1):
            title = track.get("trackName", "Без назви")
            artist = track.get("artistName", "Невідомий виконавець")
            link = track.get("trackViewUrl")
            if link:
                lines.append(f"{index}. [{title} — {artist}]({link})")
            else:
                lines.append(f"{index}. {title} — {artist}")
        lines.append("\nПосилання ведуть до сторінок композицій в Apple/iTunes.")
        bot.send_message(chat_id, "\n".join(lines), parse_mode="Markdown", disable_web_page_preview=True)
        db.log_event(chat_id, "music_search", term[:100])
        logger.info("Користувач %s виконав пошук музики", chat_id)
    except Exception:
        logger.exception("Помилка під час пошуку музики для користувача %s", chat_id)
        bot.send_message(chat_id, "Не вдалося отримати музику з API. Спробуй трохи пізніше.")

@bot.message_handler(commands=["start"])
def start(message):
    db.log_event(message.from_user.id, "start", "")
    logger.info("Команда /start від користувача %s", message.from_user.id)
    bot.send_message(
        message.chat.id,
        "Привіт! 🎶 Я бот про музику та її вплив на настрій.\n\n"
        "Обери свій настрій, дізнайся цікаві факти або знайди композиції.",
        reply_markup=main_menu()
    )

@bot.message_handler(commands=["menu"])
def menu(message):
    db.log_event(message.from_user.id, "menu", "")
    bot.send_message(message.chat.id, "Головне меню:", reply_markup=main_menu())

@bot.message_handler(commands=["usd"])
def usd_legacy(message):
    # Команда залишена відповідно до переліку команд у завданні.
    db.log_event(message.from_user.id, "facts_command", "/usd")
    bot.send_message(message.chat.id, "🧠 Цікавий факт:\n" + FACTS[0])

@bot.callback_query_handler(func=lambda call: True)
def callbacks(call):
    user_id = call.from_user.id
    try:
        if call.data == "menu":
            bot.answer_callback_query(call.id)
            bot.edit_message_text("Головне меню:", call.message.chat.id,
                                  call.message.message_id, reply_markup=main_menu())
        elif call.data == "moods":
            bot.answer_callback_query(call.id)
            bot.edit_message_text("Як ти почуваєшся зараз?", call.message.chat.id,
                                  call.message.message_id, reply_markup=mood_keyboard())
            db.log_event(user_id, "open_moods", "")
        elif call.data.startswith("mood:"):
            key = call.data.split(":", 1)[1]
            if key not in MOODS:
                bot.answer_callback_query(call.id, "Невідомий настрій")
                return
            label, query, genre = MOODS[key]
            db.save_mood(user_id, key, genre)
            db.log_event(user_id, "mood_selected", key)
            logger.info("Користувач %s обрав настрій: %s", user_id, key)
            bot.answer_callback_query(call.id, "Настрій збережено")
            bot.edit_message_text(
                f"Твій вибір: {label}\n\n"
                f"Можеш спробувати: *{genre}*.\n"
                "Музика впливає на людей по-різному — обирай те, що тобі комфортно.",
                call.message.chat.id, call.message.message_id,
                parse_mode="Markdown",
                reply_markup=types.InlineKeyboardMarkup().add(
                    types.InlineKeyboardButton("🎵 Знайти композиції", callback_data=f"query:{query}"),
                    types.InlineKeyboardButton("⬅️ До меню", callback_data="menu")
                )
            )
        elif call.data.startswith("query:"):
            query = call.data.split(":", 1)[1]
            bot.answer_callback_query(call.id)
            send_music_results(call.message.chat.id, query)
        elif call.data == "search":
            bot.answer_callback_query(call.id)
            msg = bot.send_message(call.message.chat.id, "Напиши назву пісні, виконавця або жанр:")
            bot.register_next_step_handler(msg, process_search)
            db.log_event(user_id, "search_prompt", "")
        elif call.data == "facts":
            bot.answer_callback_query(call.id)
            fact = FACTS[len(FACTS) % len(FACTS)]
            bot.send_message(call.message.chat.id, "🧠 *Музика та емоції*\n\n" + fact,
                             parse_mode="Markdown", reply_markup=main_menu())
            db.log_event(user_id, "read_fact", "")
        elif call.data == "history":
            bot.answer_callback_query(call.id)
            history = db.get_mood_history(user_id)
            if history:
                lines = ["📖 *Твої останні вибори настрою:*"]
                for mood, genre, created_at in history:
                    label = MOODS.get(mood, (mood, "", ""))[0]
                    lines.append(f"• {label} — {genre} ({created_at})")
                text = "\n".join(lines)
            else:
                text = "Історія поки порожня. Спочатку обери свій настрій 🎭"
            bot.send_message(call.message.chat.id, text, parse_mode="Markdown",
                             reply_markup=main_menu())
            db.log_event(user_id, "view_history", "")
    except Exception:
        logger.exception("Помилка обробки callback від користувача %s", user_id)
        bot.answer_callback_query(call.id, "Сталася помилка")

def process_search(message):
    term = (message.text or "").strip()
    if not term:
        bot.send_message(message.chat.id, "Запит порожній. Натисни /menu та спробуй ще раз.")
        return
    if len(term) > 100:
        bot.send_message(message.chat.id, "Запит задовгий. Введи до 100 символів.")
        return
    send_music_results(message.chat.id, term)

@bot.message_handler(func=lambda message: True, content_types=["text"])
def fallback(message):
    bot.send_message(message.chat.id, "Скористайся кнопками меню або командами /start чи /menu.",
                     reply_markup=main_menu())

if __name__ == "__main__":
    db.init_db()
    logger.info("Бот запускається")
    try:
        bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=30)
    except Exception:
        logger.exception("Критична помилка роботи бота")
        raise
