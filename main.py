import os, threading
from flask import Flask
app = Flask(__name__)
@app.route('/')
def home():
    return "Bot is Online!"
def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
threading.Thread(target=run_web, daemon=True).start()
import yfinance as yf
import pandas as pd
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes

TOKEN = "8251072725:AAE5G8qwUz2m7AEmgm20qAedM_u_4lVDkK8"

PAIRS = {
    "EUR/USD": "EURUSD=X",
    "GBP/USD": "GBPUSD=X",
    "USD/JPY": "USDJPY=X",
    "AUD/USD": "AUDUSD=X",
    "EUR/GBP": "EURGBP=X",
    "USD/CHF": "USDCHF=X",
}

def get_signal(symbol):
    df = yf.download(symbol, period="1d", interval="1m", progress=False)
    if df.empty or len(df) < 30:
        return None
    close = df['Close']
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]
    close = close.squeeze()
    price = float(close.iloc[-1])

    # RSI
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(14).mean()
    loss = -delta.where(delta < 0, 0).rolling(14).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    rsi_val = float(rsi.iloc[-1])

    # EMA
    ema9 = float(close.ewm(span=9).mean().iloc[-1])
    ema21 = float(close.ewm(span=21).mean().iloc[-1])

    # Support / Resistance - last 30 candles
    recent = close.tail(30)
    support = float(recent.min())
    resistance = float(recent.max())

    # Scalping - last candle
    last_candle_up = float(close.iloc[-1]) > float(close.iloc[-2])

    votes_buy = 0
    votes_sell = 0
    reasons = []

    # A - RSI
    if rsi_val < 30:
        votes_buy += 1; reasons.append("RSI Oversold CALL")
    elif rsi_val > 70:
        votes_sell += 1; reasons.append("RSI Overbought PUT")
    else:
        reasons.append(f"RSI Neutral {rsi_val:.1f}")

    # B - EMA
    if ema9 > ema21:
        votes_buy += 1; reasons.append("EMA9 > EMA21 CALL")
    else:
        votes_sell += 1; reasons.append("EMA9 < EMA21 PUT")

    # D - S/R
    dist_sup = abs(price - support) / price * 100
    dist_res = abs(price - resistance) / price * 100
    if dist_sup < 0.05:
        votes_buy += 1; reasons.append("Near Support CALL")
    elif dist_res < 0.05:
        votes_sell += 1; reasons.append("Near Resistance PUT")
    else:
        reasons.append("Mid-range")

    # C - Scalping
    if last_candle_up:
        votes_buy += 1; reasons.append("Last candle UP")
    else:
        votes_sell += 1; reasons.append("Last candle DOWN")

    if votes_buy >= 3:
        direction = "CALL 🟢 UP"
        conf = 75 + votes_buy * 5
    elif votes_sell >= 3:
        direction = "PUT 🔴 DOWN"
        conf = 75 + votes_sell * 5
    else:
        direction = "NO TRADE ⚪ WAIT"
        conf = 50

    return price, rsi_val, ema9, ema21, support, resistance, direction, conf, reasons

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kb = [[InlineKeyboardButton(p, callback_data=f"pair_{p}")] for p in PAIRS]
    await update.message.reply_text("🤖 NEW BOT - A+B+C+D\n\nChoose Pair:", reply_markup=InlineKeyboardMarkup(kb))

async def on_pair(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    pair = q.data.replace("pair_", "")
    context.user_data["pair"] = pair
    kb = [
        [InlineKeyboardButton("5s", callback_data="exp_5s"), InlineKeyboardButton("10s", callback_data="exp_10s"), InlineKeyboardButton("15s", callback_data="exp_15s")],
        [InlineKeyboardButton("30s", callback_data="exp_30s"), InlineKeyboardButton("1min", callback_data="exp_1min")],
    ]
    await q.edit_message_text(f"Pair: {pair}\n\nChoose Expiry:", reply_markup=InlineKeyboardMarkup(kb))

async def on_exp(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    exp = q.data.replace("exp_", "")
    pair = context.user_data.get("pair", "EUR/USD")
    symbol = PAIRS[pair]
    await q.edit_message_text(f"⏳ Analyzing {pair} for {exp}...")
    res = get_signal(symbol)
    if not res:
        await q.edit_message_text("No data, try again.")
        return
    price, rsi_val, ema9, ema21, sup, resis, direction, conf, reasons = res
    txt = f"🔥 SIGNAL - {pair}\n\nDirection: {direction}\nExpiry: {exp}\nPrice: {price:.5f}\nConfidence: {conf}%\n\nAnalysis:\n• RSI: {rsi_val:.1f}\n• EMA9: {ema9:.5f} | EMA21: {ema21:.5f}\n• Support: {sup:.5f} | Resistance: {resis:.5f}\n\nVotes:\n" + "\n".join([f"• {r}" for r in reasons]) + "\n\n/start for new signal"
    await q.edit_message_text(txt)

app = ApplicationBuilder().token(TOKEN).build()
app.add_handler(CommandHandler("start", start))
app.add_handler(CallbackQueryHandler(on_pair, pattern="^pair_"))
app.add_handler(CallbackQueryHandler(on_exp, pattern="^exp_"))
print("New Bot running...")
app.run_polling()
