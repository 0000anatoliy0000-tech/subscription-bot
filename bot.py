import sqlite3
from datetime import datetime, timedelta
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, ConversationHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler
from flask import Flask
import threading

# ===== НАСТРОЙКИ =====
TOKEN = "8610233782:AAEsGVvCRIyDPOG9pxZVHxsjjb1H5Plexo4"

# Flask-сервер для Render
app_flask = Flask(__name__)

@app_flask.route('/')
def health():
    return "Bot is running!", 200

@app_flask.route('/health')
def health_check():
    return "OK", 200

def run_flask():
    import os
    port = int(os.environ.get("PORT", 5000))
    app_flask.run(host="0.0.0.0", port=port)

flask_thread = threading.Thread(target=run_flask)
flask_thread.start()

# ===== СОСТОЯНИЯ ДЛЯ ДИАЛОГА =====
NAME, AMOUNT, DATE, PERIOD, SUB_TYPE = range(5)
REMOVE_SELECT, REMOVE_CONFIRM = range(5, 7)

# ===== БАЗА ДАННЫХ =====
conn = sqlite3.connect("subscriptions.db", check_same_thread=False)
cursor = conn.cursor()
cursor.execute("""
CREATE TABLE IF NOT EXISTS subs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    service TEXT,
    amount REAL,
    date TEXT,
    period TEXT,
    sub_type TEXT
)
""")
conn.commit()

# ===== ФУНКЦИИ =====
def add_sub(user_id, service, amount, date, period, sub_type):
    cursor.execute("INSERT INTO subs (user_id, service, amount, date, period, sub_type) VALUES (?, ?, ?, ?, ?, ?)",
                   (user_id, service, amount, date, period, sub_type))
    conn.commit()

def get_subs(user_id):
    cursor.execute("SELECT id, service, amount, date, period, sub_type FROM subs WHERE user_id = ?", (user_id,))
    return cursor.fetchall()

def get_sub_by_id(sub_id, user_id):
    cursor.execute("SELECT id, service, amount, date, period, sub_type FROM subs WHERE id = ? AND user_id = ?", (sub_id, user_id))
    return cursor.fetchone()

def delete_sub(sub_id, user_id):
    cursor.execute("DELETE FROM subs WHERE id = ? AND user_id = ?", (sub_id, user_id))
    conn.commit()
    return cursor.rowcount > 0

def get_upcoming_subs(user_id, days):
    today = datetime.now().date()
    future = today + timedelta(days=days)
    result = []
    subs = get_subs(user_id)
    
    for sub_id, service, amount, date_str, period, sub_type in subs:
        try:
            base_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except:
            continue
        
        if period == "месяц":
            current = base_date
            while current <= future:
                if current >= today:
                    result.append((service, amount, current.strftime("%Y-%m-%d"), period, sub_type))
                if current.month == 12:
                    current = current.replace(year=current.year + 1, month=1)
                else:
                    current = current.replace(month=current.month + 1)
        else:
            if base_date >= today and base_date <= future:
                result.append((service, amount, date_str, period, sub_type))
    
    result.sort(key=lambda x: x[2])
    return result

def get_today_subs(user_id):
    today = datetime.now().date().strftime("%Y-%m-%d")
    upcoming = get_upcoming_subs(user_id, 0)
    return [s for s in upcoming if s[2] == today]

# ===== КОМАНДЫ (БЕЗ MARKDOWN) =====
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "📋 Бот для контроля подписок\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "👋 Привет! Я помогу тебе не пропустить списания по подпискам.\n\n"
        "🔹 Добавь подписку через /add\n"
        "🔹 Получи список через /list\n"
        "🔹 Узнай списания через /today или /week\n"
        "🔹 Удали подписку через /remove\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "📌 Всё просто — попробуй!"
    )
    await update.message.reply_text(text)

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "❓ Помощь\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "🔹 /add — добавить подписку\n"
        "🔹 /remove — удалить подписку\n"
        "🔹 /list — список всех подписок\n"
        "🔹 /today — списания сегодня\n"
        "🔹 /week — списания на 7 дней\n"
        "🔹 /cancel — отменить действие\n"
        "🔹 /help — эта справка\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "💡 Совет: Подписки с периодом 'месяц' будут напоминать каждый месяц!"
    )
    await update.message.reply_text(text)

# ===== ДОБАВЛЕНИЕ ПОДПИСКИ =====
async def add_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "✏️ Добавление новой подписки\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "📌 Шаг 1 из 5\n\n"
        "Введите название сервиса\n"
        "Пример: Netflix, YouTube, Spotify"
    )
    await update.message.reply_text(text)
    return NAME

async def add_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['service'] = update.message.text
    await update.message.reply_text(
        f"✅ Сервис: {update.message.text}\n\n"
        "📌 Шаг 2 из 5\n\n"
        "Введите стоимость (только число)\n"
        "Пример: 399"
    )
    return AMOUNT

async def add_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        amount = float(update.message.text)
        context.user_data['amount'] = amount
        await update.message.reply_text(
            f"✅ Стоимость: {amount} руб\n\n"
            "📌 Шаг 3 из 5\n\n"
            "Введите дату первого списания\n"
            "Формат: ГГГГ-ММ-ДД\n"
            "Пример: 2025-04-10"
        )
        return DATE
    except ValueError:
        await update.message.reply_text(
            "❌ Ошибка: нужно ввести число\n"
            "Попробуйте ещё раз: 399"
        )
        return AMOUNT

async def add_date(update: Update, context: ContextTypes.DEFAULT_TYPE):
    date_str = update.message.text
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        context.user_data['date'] = date_str
        
        keyboard = [
            [InlineKeyboardButton("📆 Ежемесячно", callback_data="period_month")],
            [InlineKeyboardButton("📅 Ежегодно", callback_data="period_year")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            f"✅ Дата: {date_str}\n\n"
            "📌 Шаг 4 из 5\n\n"
            "Выберите период списания:",
            reply_markup=reply_markup
        )
        return PERIOD
    except ValueError:
        await update.message.reply_text(
            "❌ Неверный формат даты\n\n"
            "Используйте формат: ГГГГ-ММ-ДД\n"
            "Пример: 2025-04-10"
        )
        return DATE

async def add_period(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    period_map = {
        "period_month": "месяц",
        "period_year": "год"
    }
    period = period_map.get(query.data, "месяц")
    context.user_data['period'] = period
    
    keyboard = [
        [InlineKeyboardButton("🔄 Обычная подписка", callback_data="type_sub")],
        [InlineKeyboardButton("🎁 Пробный период", callback_data="type_trial")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    period_emoji = "📆 Ежемесячно" if period == "месяц" else "📅 Ежегодно"
    await query.edit_message_text(
        f"✅ Период: {period_emoji}\n\n"
        "📌 Шаг 5 из 5\n\n"
        "Выберите тип:",
        reply_markup=reply_markup
    )
    return SUB_TYPE

async def add_sub_type(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    type_map = {
        "type_sub": "подписка",
        "type_trial": "пробный"
    }
    sub_type = type_map.get(query.data, "подписка")
    
    user_id = update.effective_user.id
    service = context.user_data['service']
    amount = context.user_data['amount']
    date = context.user_data['date']
    period = context.user_data['period']
    
    add_sub(user_id, service, amount, date, period, sub_type)
    
    period_text = "каждый месяц" if period == "месяц" else "раз в год"
    type_emoji = "🔄" if sub_type == "подписка" else "🎁"
    period_emoji = "📆" if period == "месяц" else "📅"
    
    text = (
        f"✅ Подписка добавлена!\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"📌 Сервис: {service}\n"
        f"💰 Стоимость: {amount} руб\n"
        f"{period_emoji} Период: {period_text}\n"
        f"📅 Первое списание: {date}\n"
        f"{type_emoji} Тип: {sub_type}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"✨ Я буду напоминать о списаниях!"
    )
    await query.edit_message_text(text)
    
    context.user_data.clear()
    return ConversationHandler.END

# ===== УДАЛЕНИЕ ПОДПИСКИ =====
async def remove_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    subs = get_subs(user_id)
    
    if not subs:
        await update.message.reply_text(
            "📭 Нет подписок\n━━━━━━━━━━━━━━━━━━━━\n\nУ вас пока нет подписок для удаления.\nДобавьте через /add"
        )
        return ConversationHandler.END
    
    keyboard = []
    for sub in subs:
        sub_id, service, amount, date, period, sub_type = sub
        period_emoji = "📆" if period == "месяц" else "📅"
        keyboard.append([InlineKeyboardButton(
            f"{period_emoji} {service} — {amount} руб",
            callback_data=f"del_{sub_id}"
        )])
    
    keyboard.append([InlineKeyboardButton("❌ Отмена", callback_data="del_cancel")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        "🗑️ Удаление подписки\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "Выберите подписку для удаления:",
        reply_markup=reply_markup
    )
    return REMOVE_SELECT

async def remove_select(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    if query.data == "del_cancel":
        await query.edit_message_text("❌ Удаление отменено")
        return ConversationHandler.END
    
    sub_id = int(query.data.split("_")[1])
    user_id = update.effective_user.id
    sub = get_sub_by_id(sub_id, user_id)
    
    if not sub:
        await query.edit_message_text("❌ Ошибка: подписка не найдена")
        return ConversationHandler.END
    
    context.user_data['remove_id'] = sub_id
    context.user_data['remove_name'] = sub[1]
    
    keyboard = [
        [
            InlineKeyboardButton("✅ Да, удалить", callback_data="remove_yes"),
            InlineKeyboardButton("❌ Нет, отмена", callback_data="remove_no")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        f"⚠️ Подтверждение\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"Вы уверены, что хотите удалить подписку {sub[1]}?",
        reply_markup=reply_markup
    )
    return REMOVE_CONFIRM

async def remove_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    if query.data == "remove_no":
        await query.edit_message_text("❌ Удаление отменено")
        return ConversationHandler.END
    
    sub_id = context.user_data.get('remove_id')
    user_id = update.effective_user.id
    sub_name = context.user_data.get('remove_name')
    
    if delete_sub(sub_id, user_id):
        await query.edit_message_text(
            f"✅ Подписка удалена!\n━━━━━━━━━━━━━━━━━━━━\n\n• {sub_name} больше не будет отслеживаться."
        )
    else:
        await query.edit_message_text("❌ Ошибка при удалении")
    
    context.user_data.clear()
    return ConversationHandler.END

# ===== ОСТАЛЬНЫЕ КОМАНДЫ =====
async def list_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    subs = get_subs(update.effective_user.id)
    if not subs:
        await update.message.reply_text(
            "📭 Нет подписок\n━━━━━━━━━━━━━━━━━━━━\n\nУ вас пока нет подписок. Добавьте через /add"
        )
        return
    
    text = "📋 Мои подписки\n━━━━━━━━━━━━━━━━━━━━\n\n"
    total_monthly = 0
    total_yearly = 0
    
    for sub_id, service, amount, date, period, sub_type in subs:
        period_emoji = "🔄" if period == "месяц" else "📅"
        type_emoji = "🔴" if sub_type == "подписка" else "🎁"
        text += f"{type_emoji} {service} — {amount} руб {period_emoji}\n"
        text += f"   └─ Первое: {date}\n\n"
        
        if period == "месяц":
            total_monthly += amount
        else:
            total_yearly += amount
    
    text += "━━━━━━━━━━━━━━━━━━━━\n"
    text += f"💰 Ежемесячно: {total_monthly} руб\n"
    text += f"💵 Ежегодно: {total_yearly} руб"
    
    await update.message.reply_text(text)

async def today_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    subs = get_today_subs(update.effective_user.id)
    if not subs:
        await update.message.reply_text(
            "✅ Списаний нет\n━━━━━━━━━━━━━━━━━━━━\n\nСегодня списаний не ожидается!"
        )
        return
    
    text = "⚠️ Списания СЕГОДНЯ\n━━━━━━━━━━━━━━━━━━━━\n\n"
    for service, amount, date, period, sub_type in subs:
        period_emoji = "🔄" if period == "месяц" else "📅"
        text += f"• {service} — {amount} руб {period_emoji}\n"
    
    await update.message.reply_text(text)

async def week_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    subs = get_upcoming_subs(update.effective_user.id, 7)
    if not subs:
        await update.message.reply_text(
            "📅 Нет списаний\n━━━━━━━━━━━━━━━━━━━━\n\nНа ближайшие 7 дней списаний нет."
        )
        return
    
    text = "📅 Списания на неделю\n━━━━━━━━━━━━━━━━━━━━\n\n"
    for service, amount, date, period, sub_type in subs:
        period_emoji = "🔄" if period == "месяц" else "📅"
        text += f"📌 {service} — {amount} руб {period_emoji}\n"
        text += f"   └─ 📅 {date}\n\n"
    
    await update.message.reply_text(text)

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Действие отменено")
    context.user_data.clear()
    return ConversationHandler.END

# ===== ЗАПУСК =====
def main():
    app = Application.builder().token(TOKEN).build()
    
    # ОБЫЧНЫЕ КОМАНДЫ
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("list", list_command))
    app.add_handler(CommandHandler("today", today_command))
    app.add_handler(CommandHandler("week", week_command))
    
    # ДИАЛОГИ
    add_conv = ConversationHandler(
        entry_points=[CommandHandler("add", add_start)],
        states={
            NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_name)],
            AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_amount)],
            DATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_date)],
            PERIOD: [CallbackQueryHandler(add_period, pattern="^(period_month|period_year)$")],
            SUB_TYPE: [CallbackQueryHandler(add_sub_type, pattern="^(type_sub|type_trial)$")],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    
    remove_conv = ConversationHandler(
        entry_points=[CommandHandler("remove", remove_start)],
        states={
            REMOVE_SELECT: [CallbackQueryHandler(remove_select, pattern="^(del_|del_cancel)")],
            REMOVE_CONFIRM: [CallbackQueryHandler(remove_confirm, pattern="^(remove_yes|remove_no)$")],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    
    app.add_handler(add_conv)
    app.add_handler(remove_conv)
    
    print("✅ Бот запущен. Нажми Ctrl+C для остановки.")
    app.run_polling()

if __name__ == "__main__":
    main()