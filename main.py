import telebot
from telebot import types
from config import TOKEN, ADMINS
from database import get_connection, init_db
from datetime import datetime
import logging

logging.basicConfig(
    filename='bot.log',
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    encoding='utf-8'
)

init_db()
bot = telebot.TeleBot(TOKEN)

def main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(types.KeyboardButton("📋 Каталог"), types.KeyboardButton("ℹ️ Інфо"))
    markup.add(types.KeyboardButton("❓ Допомога"), types.KeyboardButton("📝 Залишити відгук"))
    return markup

@bot.message_handler(commands=['start'])
def start(message):
    logging.info(f"User {message.from_user.id} started the bot")
    bot.send_message(message.chat.id, f"🐾 Вітаю, {message.from_user.first_name}!", reply_markup=main_menu())

@bot.message_handler(commands=['catalog'])
def catalog(message):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, price FROM pets WHERE available = 1")
    pets = cursor.fetchall()
    conn.close()

    if not pets:
        bot.send_message(message.chat.id, "На жаль, тварин немає 😢")
        return

    markup = types.InlineKeyboardMarkup(row_width=1)
    for pet in pets:
        markup.add(types.InlineKeyboardButton(f"🐾 {pet['name']} — {pet['price']} грн", callback_data=f"pet_{pet['id']}"))
    bot.send_message(message.chat.id, "📋 Оберіть тварину:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("pet_"))
def show_pet(call):
    pet_id = int(call.data.split("_")[1])
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM pets WHERE id = ?", (pet_id,))
    pet = cursor.fetchone()
    conn.close()

    caption = (f"🐾 *{pet['name']}*\n\n"
               f"📌 Тип: {pet['animal_type']}\n"
               f"🧬 Порода: {pet['breed']}\n"
               f"📅 Вік: {pet['age']} років\n"
               f"💰 Ціна: {pet['price']} грн\n\n"
               f"{pet['description']}")

    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🛒 Замовити", callback_data=f"order_{pet_id}"))
    markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data="back_to_catalog"))

    # Якщо є фото — надсилаємо фото + опис
    if pet['photo_id']:
        bot.send_photo(
            call.message.chat.id,
            pet['photo_id'],
            caption=caption,
            reply_markup=markup,
            parse_mode="Markdown"
        )
    else:
        # Якщо фото немає — надсилаємо тільки текст
        bot.send_message(
            call.message.chat.id,
            caption,
            reply_markup=markup,
            parse_mode="Markdown"
        )

    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data == "back_to_catalog")
def back_to_catalog(call):
    catalog(call.message)
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("order_"))
def start_order(call):
    pet_id = int(call.data.split("_")[1])
    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id, "📞 Введіть ваш номер телефону:")
    bot.register_next_step_handler(call.message, get_phone, pet_id)

def get_phone(message, pet_id):
    phone = message.text
    bot.send_message(message.chat.id, "🏠 Введіть адресу доставки:")
    bot.register_next_step_handler(message, get_address, pet_id, phone)

def get_address(message, pet_id, phone):
    address = message.text
    user_id = message.from_user.id
    username = message.from_user.username or "без username"

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO orders (user_id, username, pet_id, phone, address, status, created_at)
        VALUES (?, ?, ?, ?, ?, 'pending', ?)
    """, (user_id, username, pet_id, phone, address, datetime.now().strftime("%Y-%m-%d %H:%M")))
    order_id = cursor.lastrowid
    conn.commit()
    conn.close()

    bot.send_message(message.chat.id, f"✅ Замовлення №{order_id} прийнято!")

    for admin_id in ADMINS:
        try:
            bot.send_message(admin_id, f"🆕 *НОВЕ ЗАМОВЛЕННЯ №{order_id}*\n👤 @{username}\n📞 {phone}\n🏠 {address}\n🛒 Товар ID: {pet_id}", parse_mode="Markdown")
        except:
            pass

# ==================== АДМІН ПАНЕЛЬ ====================
@bot.message_handler(commands=['admin'])
def admin_panel(message):
    if message.from_user.id not in ADMINS:
        bot.send_message(message.chat.id, "⛔ Доступ заборонено.")
        return

    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("📦 Замовлення", callback_data="admin_orders"),
        types.InlineKeyboardButton("➕ Додати тварину", callback_data="admin_add_pet")
    )
    markup.add(
        types.InlineKeyboardButton("➖ Видалити тварину", callback_data="admin_remove"),
        types.InlineKeyboardButton("📊 Статистика", callback_data="admin_stats")
    )
    markup.add(
        types.InlineKeyboardButton("📝 Відгуки", callback_data="admin_feedbacks")
    )
    bot.send_message(message.chat.id, "🛠 *Адмін-панель Pet Store*", reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data == "admin_orders")
def admin_orders(call):
    if call.from_user.id not in ADMINS: return
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, phone, address, status FROM orders ORDER BY id DESC LIMIT 8")
    orders = cursor.fetchall()
    conn.close()

    text = "📦 *Останні замовлення:*\n\n"
    for o in orders:
        text += f"№{o['id']} | @{o['username']} | {o['phone']} | {o['status']}\n"
    bot.send_message(call.message.chat.id, text, parse_mode="Markdown")
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data == "admin_stats")
def admin_stats(call):
    if call.from_user.id not in ADMINS: return
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM orders")
    total = cursor.fetchone()[0]
    cursor.execute("SELECT SUM(price) FROM pets")
    value = cursor.fetchone()[0] or 0
    conn.close()
    bot.send_message(call.message.chat.id, f"📊 Замовлень: {total}\nЗагальна вартість: {value} грн", parse_mode="Markdown")
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data == "admin_feedbacks")
def admin_feedbacks(call):
    if call.from_user.id not in ADMINS:
        return

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT username, text, created_at FROM feedbacks ORDER BY id DESC LIMIT 10")
    feedbacks = cursor.fetchall()
    conn.close()

    if not feedbacks:
        bot.send_message(call.message.chat.id, "Відгуків поки немає.")
        bot.answer_callback_query(call.id)
        return

    text = "📝 *Останні відгуки:*\n\n"
    for fb in feedbacks:
        text += f"👤 @{fb['username']}\n💬 {fb['text']}\n📅 {fb['created_at']}\n\n"

    bot.send_message(call.message.chat.id, text, parse_mode="Markdown")
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data == "admin_add_pet")
def admin_add_pet_start(call):
    if call.from_user.id not in ADMINS: return
    bot.send_message(call.message.chat.id, "📝 Введіть назву тварини:")
    bot.register_next_step_handler(call.message, add_pet_name)
    bot.answer_callback_query(call.id)

def add_pet_name(message):
    bot.temp_data = {"name": message.text}
    bot.send_message(message.chat.id, "📌 Введіть тип (Кіт / Собака / Птах / Гризун):")
    bot.register_next_step_handler(message, add_pet_type)

def add_pet_type(message):
    bot.temp_data["type"] = message.text
    bot.send_message(message.chat.id, "🧬 Введіть породу:")
    bot.register_next_step_handler(message, add_pet_breed)

def add_pet_breed(message):
    bot.temp_data["breed"] = message.text
    bot.send_message(message.chat.id, "📅 Введіть вік (років):")
    bot.register_next_step_handler(message, add_pet_age)

def add_pet_age(message):
    try:
        bot.temp_data["age"] = int(message.text)
    except:
        bot.send_message(message.chat.id, "Вік має бути числом!")
        return
    bot.send_message(message.chat.id, "💰 Введіть ціну (грн):")
    bot.register_next_step_handler(message, add_pet_price)

def add_pet_price(message):
    try:
        bot.temp_data["price"] = float(message.text)
    except:
        bot.send_message(message.chat.id, "Ціна має бути числом!")
        return
    bot.send_message(message.chat.id, "📝 Введіть опис:")
    bot.register_next_step_handler(message, add_pet_description)

def add_pet_description(message):
    bot.temp_data["description"] = message.text
    bot.send_message(message.chat.id, "🖼 Надішліть фото (або «пропустити»):")
    bot.register_next_step_handler(message, add_pet_photo)

def add_pet_photo(message):
    photo_id = None
    if message.content_type == 'photo':
        photo_id = message.photo[-1].file_id

    data = bot.temp_data
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO pets (name, animal_type, breed, age, price, description, photo_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (data["name"], data["type"], data["breed"], data["age"], data["price"], data["description"], photo_id))
    conn.commit()
    conn.close()

    bot.send_message(message.chat.id, f"✅ Тварину «{data['name']}» додано!")
    if hasattr(bot, 'temp_data'):
        del bot.temp_data

# ==================== ВИДАЛЕННЯ ТВАРИНИ ====================
@bot.callback_query_handler(func=lambda call: call.data == "admin_remove")
def admin_remove_list(call):
    if call.from_user.id not in ADMINS: return
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name FROM pets ORDER BY id DESC")
    pets = cursor.fetchall()
    conn.close()

    if not pets:
        bot.send_message(call.message.chat.id, "Тварин немає для видалення.")
        return

    markup = types.InlineKeyboardMarkup(row_width=1)
    for pet in pets:
        markup.add(types.InlineKeyboardButton(f"🗑 {pet['name']}", callback_data=f"delete_pet_{pet['id']}"))

    bot.send_message(call.message.chat.id, "🗑 *Оберіть тварину для видалення:*", reply_markup=markup, parse_mode="Markdown")
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("delete_pet_"))
def delete_pet(call):
    if call.from_user.id not in ADMINS:
        return
    
    pet_id = int(call.data.split("_")[2])

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM pets WHERE id = ?", (pet_id,))
    conn.commit()
    conn.close()

    bot.answer_callback_query(call.id, "✅ Тварину видалено!")

    bot.send_message(
        call.message.chat.id,
        "✅ Тварину успішно видалено!\n\n"
        "Натисніть /admin, щоб повернутися в меню."
    )

# ==================== ВІДГУКИ ====================
@bot.message_handler(commands=['feedback'])
def feedback_start(message):
    bot.send_message(message.chat.id, "📝 Напишіть свій відгук одним повідомленням:")
    bot.register_next_step_handler(message, save_feedback)

def save_feedback(message):
    user_id = message.from_user.id
    username = message.from_user.username or "без username"
    text = message.text

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO feedbacks (user_id, username, text, created_at)
        VALUES (?, ?, ?, ?)
    """, (user_id, username, text, datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    conn.close()

    bot.send_message(message.chat.id, "✅ Дякуємо! Ваш відгук надіслано адміністратору.")

    for admin_id in ADMINS:
        try:
            bot.send_message(
                admin_id,
                f"📝 *НОВИЙ ВІДГУК*\n\n"
                f"👤 @{username} (ID: {user_id})\n"
                f"💬 {text}",
                parse_mode="Markdown"
            )
        except:
            pass

    logging.info(f"Feedback from {username}: {text}")

# ==================== ТЕКСТОВІ ПОВІДОМЛЕННЯ ====================
@bot.message_handler(content_types=['text'])
def handle_text(message):
    text = message.text.lower().strip()
    user_id = message.from_user.id
    username = message.from_user.username or "без username"

    logging.info(f"User {user_id} (@{username}) написав: {message.text}")

    # Привітання
    if any(word in text for word in ["привіт", "добрий", "вітаю", "hello", "hi"]):
        bot.send_message(message.chat.id, f"Вітаю, {message.from_user.first_name}! 🐾 Чим можу допомогти?", reply_markup=main_menu())

    # Каталог / які є тварини
    elif any(word in text for word in ["каталог", "які є", "тварини", "які тварини", "показати тварин", "список"]):
        logging.info(f"User {user_id} відкрив каталог через текст")
        catalog(message)

    # Як замовити
    elif any(word in text for word in ["як замовити", "як зробити замовлення", "замовити", "хочу купити", "купити"]):
        bot.send_message(
            message.chat.id,
            "📋 Щоб зробити замовлення:\n\n"
            "1. Натисніть кнопку **📋 Каталог**\n"
            "2. Оберіть тварину\n"
            "3. Натисніть **🛒 Замовити**\n"
            "4. Введіть телефон і адресу\n\n"
            "Готовий допомогти! 🐾"
        )

    # Відгук
    elif any(word in text for word in ["відгук", "feedback", "залишити відгук", "написати відгук"]):
        feedback_start(message)

    # Допомога
    elif any(word in text for word in ["допомога", "help", "що вмієш", "команди"]):
        bot.send_message(
            message.chat.id,
            "📋 *Доступні команди:*\n\n"
            "/start — Почати\n"
            "/catalog — Каталог тварин\n"
            "/feedback — Залишити відгук\n"
            "/admin — Адмін-панель (тільки для адміністраторів)",
            parse_mode="Markdown"
        )

    else:
        bot.send_message(
            message.chat.id,
            "Вибач, я поки що не розумію це повідомлення 😊\n"
            "Спробуй натиснути кнопки меню або напиши /help",
            reply_markup=main_menu()
        )

print("🤖 Бот Pet Store (повна версія з відгуками) запущено!")
bot.polling(none_stop=True)