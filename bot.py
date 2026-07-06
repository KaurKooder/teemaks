import asyncio
import os
import sys
from telegram import Update
from telegram.ext import Application, MessageHandler, filters, ContextTypes
from truckScript import täida_vignette
from telegram import KeyboardButton, ReplyKeyboardMarkup, WebAppInfo

# --- KONFIGURATSIOON ---
TOKEN = "8699509089:AAFLuVPypZHyC2NTsN2peWyO2alkRtjIZMk"
LUBATUD_KASUTAJAD = [8012771004]

# .exe või .py
if getattr(sys, 'frozen', False):
    # Kui jookseb EXE-na
    BASE_DIR = os.path.dirname(sys.executable)
else:
    # Kui jookseb .py skriptina
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

print(f"DEBUG: Kasutan kausta: {BASE_DIR}") # See aitab sul näha, kuhu ta faile teeb

# --- TAUSTAKONTROLL: SAADAB FAILID KASUTAJALE (Jookseb iga sekund) ---
async def kontrolli_faile(context: ContextTypes.DEFAULT_TYPE):

    # 1. TEEKONNA KAART
    kaardi_rada = os.path.join(BASE_DIR, "teekond_kaart.png")
    if os.path.exists(kaardi_rada) and os.path.exists(os.path.join(BASE_DIR, "ootan_kaarti.txt")):
        try:
            with open(kaardi_rada, "rb") as f:
                await context.bot.send_photo(
                    chat_id=LUBATUD_KASUTAJAD[0],
                    photo=f,
                    caption="🛡️ **TAANI TEEKOND!**\nVasta OK või STOP."
                )
            os.remove(kaardi_rada)
        except:
            pass

    # 2. CAPTCHA PILT
    captcha_rada = os.path.join(BASE_DIR, "captcha_pilt.png")
    if os.path.exists(captcha_rada) and os.path.exists(os.path.join(BASE_DIR, "ootan_captchat.txt")):
        try:
            with open(captcha_rada, "rb") as f:
                await context.bot.send_photo(
                    chat_id=LUBATUD_KASUTAJAD[0],
                    photo=f,
                    caption="🛡️ **EUROVIGNETTE CAPTCHA!**\nSisesta kood."
                )
            os.remove(captcha_rada)
        except:
            pass

    # --- SIIT ALATES OLID READ VALESTI TREPITUD (LIIGA PAREMAL) ---

    # 3. KINNITUSED (Saadame kõik "kinnitus_" algusega pildid)
    import glob
    kinnitus_pildid = glob.glob(os.path.join(BASE_DIR, "kinnitus_*.png"))

    for rada in kinnitus_pildid:
        try:
            failinimi = os.path.basename(rada)
            with open(rada, "rb") as f:
                await context.bot.send_photo(
                    chat_id=LUBATUD_KASUTAJAD[0],
                    photo=f,
                    caption=f"✅ Kinnitus: {failinimi.replace('kinnitus_', '').replace('.png', '')}"
                )
            os.remove(rada)
            print(f"DEBUG: Saadetud ja kustutatud: {failinimi}")
        except:
            pass

    # 4. PDF-i KONTROLL
    pdf_rada = os.path.join(BASE_DIR, "vignette_kinnitus.pdf")
    if os.path.exists(pdf_rada):
        try:
            with open(pdf_rada, "rb") as f:
                await context.bot.send_document(
                    chat_id=LUBATUD_KASUTAJAD[0],
                    document=f,
                    caption="📄 Sinu Eurovignette PDF kinnitus."
                )
            os.remove(pdf_rada)
            print("DEBUG: PDF saadetud ja kustutatud.")
        except:
            pass


# --- PÕHILINE SÕNUMITE KÄITLEJA ---
async def käitle_telegrami_sõnumit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id not in LUBATUD_KASUTAJAD:
        return

    tekst = update.message.text.strip().upper()

    # 1. KAS OOTAME KAARDI KINNITUST?
    if os.path.exists(os.path.join(BASE_DIR, "ootan_kaarti.txt")):
        if tekst in ["A", "B", "C", "STOP"]:
            with open(os.path.join(BASE_DIR, "vastus_kaart.txt"), "w") as f:
                f.write(tekst)
            await update.message.reply_text(f"✅ Saatsin brauserisse: {tekst}")
            return  # Lõpetame siin!
        else:
            await update.message.reply_text("⚠️ Vasta ainult A, B, C või STOP!")
            return

    # 2. KAS OOTAME CAPTCHAT?
    if os.path.exists(os.path.join(BASE_DIR, "ootan_captchat.txt")):
        with open(os.path.join(BASE_DIR, "vastus_captcha.txt"), "w") as f:
            f.write(tekst)
        await update.message.reply_text(f"📥 Kood `{tekst}` saadetud.")
        return

    # 3. UUS TELLIMUS
    osad = tekst.split()
    if len(osad) >= 7:
        riik, auto_nr, algus_kp, lopp_kp, kellaaeg, alguskoht = osad[0:6]
        loppkoht = " ".join(osad[6:])

        await update.message.reply_text(f"🚀 Käivitan boti: {auto_nr}")

        # OLULINE: Käivitame taustal ja bot läheb kohe tagasi kuulama!
        asyncio.create_task(asyncio.to_thread(
            täida_vignette, riik, auto_nr, algus_kp, lopp_kp, kellaaeg, alguskoht, loppkoht
        ))
    else:
        await update.message.reply_text("❌ Vigane formaat! Saada 7 osa.")


# --- PROGRAMMI KÄIVITAMINE ---
if __name__ == '__main__':
    # Puhastame vanad failid
    ajutised = ["ootan_captchat.txt", "vastus_captcha.txt", "captcha_pilt.png",
                "ootan_kaarti.txt", "vastus_kaart.txt", "teekond_kaart.png",
                "kinnitus_yldine.png", "kinnitus_teekond.png", "vignette_kinnitus.pdf"]
    for f in ajutised:
        rada = os.path.join(BASE_DIR, f)
        if os.path.exists(rada): os.remove(rada)

    print("Telegrami bot ootab sõnumeid...")
    app = Application.builder().token(TOKEN).build()

    # Käivitame JobQueue taustakontrolli (iga sekund)
    if app.job_queue:
        app.job_queue.run_repeating(kontrolli_faile, interval=1, first=1)
        print("✅ Taustakontroll (failide saatmine) käivitatud.")

    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, käitle_telegrami_sõnumit))
    app.run_polling()