import os
import sys

import pandas as pd
import tkinter as tk
from tkinter import messagebox, scrolledtext
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import time
from selenium.webdriver import ActionChains


# --- SEADISTUS JA ANDMETE LAADIMINE ---

# .exe või .py
if getattr(sys, 'frozen', False):
    # Kui jookseb EXE-na
    BASE_DIR = os.path.dirname(sys.executable)
else:
    # Kui jookseb .py skriptina
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
print(f"DEBUG: Kasutan kausta: {BASE_DIR}") # See aitab sul näha, kuhu ta faile teeb


def lae_andmed():
    try:
        data = pd.read_csv('Veod.csv', dtype=str)
        data.columns = data.columns.str.strip()
        return data
    except Exception as e:
        messagebox.showerror("Faili viga", "Ei leidnud faili 'veod.csv' või on see vigane!")
        return None


def täida_eurovignette(driver, wait, row, auto_nr, algus_veeb, lopp_veeb, kellaaeg, alguskoht, loppkoht):
    """Eurovignette portaali täitmine (SE, NL, LU, DK vana) uue CSV põhjal"""
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    OOTAN_FILE = os.path.join(BASE_DIR, "ootan_captchat.txt")
    VASTUS_FILE = os.path.join(BASE_DIR, "vastus_captcha.txt")
    CAPTCHA_PNG = os.path.join(BASE_DIR, "captcha_pilt.png")
    try:
        # SAMM 1: Kuupäevade vahemik
        from_input = wait.until(EC.element_to_be_clickable((By.ID, "dateFromPicker")))
        from_input.clear()
        from_input.send_keys(algus_veeb)

        to_input = driver.find_element(By.ID, "dateToPicker")
        to_input.clear()
        to_input.send_keys(lopp_veeb)
        driver.find_element(By.XPATH, "//input[@value='Continue']").click()

        # SAMM 2: Sõiduki andmed (Riik)
        nation_select = Select(wait.until(EC.presence_of_element_located((By.ID, "ipNationality"))))

        # Kasutame uut 'riik' tulpa (default EST)
        riik_csv = str(row.get('riik', 'EST')).upper().strip()

        for option in nation_select.options:
            if option.text.startswith(f"{riik_csv} -"):
                nation_select.select_by_visible_text(option.text)
                break

        # Numbrimärk
        driver.find_element(By.ID, "licence").send_keys(auto_nr)

        # Teljed (Uues CSV-s meil telgi pole, eeldame et on 4+ ehk "1")
        # Kui sul on teljed CSV-s, kasuta row['Teljed'], muidu jääb '1'
        Select(driver.find_element(By.ID, "ipAxlesClass")).select_by_value("1")

        # Emissiooniklass (Uus tulp: 'Rootsi-Holland-Luxemburg emission class')
        euro_select = Select(driver.find_element(By.ID, "ipEmissionClass"))
        euro_csv = str(row.get('Rootsi-Holland-Luxemburg emission class', 'Euro 6')).strip()

        for option in euro_select.options:
            if euro_csv in option.text:
                euro_select.select_by_visible_text(option.text)
                break

        driver.find_element(By.ID, "submit_4").click()

        # SAMM 5: Makseviisi kinnitus
        wait.until(EC.element_to_be_clickable((By.ID, "submit_1_1"))).click()

        # SAMM 6: Kaardi andmed (Uued tulbad: 'Eurowag'i kaardi nr' ja 'Eurowag kaardi tähtaeg')
        # Eeldame, et tähtaeg on CSV-s "12/26"
        kaart_nr = str(row["Eurowag'i kaardi nr"]).strip()
        tahtaeg = str(row['Eurowag kaardi tähtaeg']).strip()  # Näiteks "12/26"
        kuu, aasta = tahtaeg.split('/')

        wait.until(EC.visibility_of_element_located((By.ID, "cardNumberFuel"))).send_keys(kaart_nr)
        Select(driver.find_element(By.ID, "monthFuel")).select_by_value(kuu.zfill(2))

        # Eurovignette ootab tavaliselt 2026 formaati, lisame "20" ette kui on "26"
        # --- PARANDATUD AASTA VALIK ---
        aasta_luhike = aasta[-2:]  # Võtab viimased 2 numbrit (nt "26")
        aasta_pikk = "20" + aasta_luhike if len(aasta_luhike) == 2 else aasta_luhike

        year_select = Select(driver.find_element(By.ID, "yearFuel"))

        try:
            # Proovime esmalt lühikest väärtust (tõenäoliselt see, mida portaal tahab)
            year_select.select_by_value(aasta_luhike)
        except:
            # Kui lühike ei sobi, proovime pikka
            year_select.select_by_value(aasta_pikk)

        # Ootame, kuni nupp id-ga 'submit_1_1' on klikitav ja vajutame
        wait.until(EC.element_to_be_clickable((By.ID, "submit_1_1"))).click()

        # --- UUS: EKRAANITÕMMIS KINNITUSEST ---
        print("Teen Eurovignette kinnitusest pilti...")
        time.sleep(2)  # Ootame hetke, et leht laeks kinnitusinfo

        # Salvestame pildi samas formaadis, mida Telegrami bot ootab
        driver.save_screenshot('kinnitus_yldine.png')

        # Kuna Eurovignette-l pole eraldi teekonna lehte nagu Taanil,
        # võime teise pildi (kinnitus_teekond.png) kustutada või teha koopia esimesest,
        # et Telegrami bot ei saaks viga faili puudumise tõttu.
        import shutil
        shutil.copy('kinnitus_yldine.png', 'kinnitus_teekond.png')

        # SAMM: Captcha käitlemine
        # --- SIIN ON VIIMANE LEHT CAPTCHAGA ---
        print("Jõudsin viimasele lehele. Otsin Captchat...")

        # --- CAPTCHA KÄITLEMINE (VIIMANE LEHT) ---
        try:
            print("Jõudsin Captcha lehele. Teen pildi ja teavitan boti...")

            # 1. TEEME PILDI (Bot saadab selle sulle kohe, kui see fail tekib)
            driver.save_screenshot('captcha_pilt.png')

            # 2. LOOME KONTROLLFAILI (Et bot saaks aru: järgmine sõnum on kood!)
            with open("ootan_captchat.txt", "w") as f:
                f.write("WAITING")

            print("Pilt tehtud ja 'ootan_captchat.txt' loodud. Ootan sinu vastust Telegramis...")

            # 3. JÄÄME TSÜKLISSE OOTAMA
            captcha_kood = ""
            while True:
                if os.path.exists("vastus_captcha.txt"):
                    with open("vastus_captcha.txt", "r") as f:
                        captcha_kood = f.read().strip()
                    if captcha_kood:
                        # Puhastame failid, et järgmine kord ei tekiks viga
                        os.remove("vastus_captcha.txt")
                        os.remove("ootan_captchat.txt")
                        break
                time.sleep(1)  # Kontrollime iga sekundi järel

            # 4. SISESTAME KOODI JA LÕPETAME
            driver.find_element(By.ID, "captcha").send_keys(captcha_kood)
            #driver.find_element(By.ID, "submit_4").click()
            print("Captcha sisestatud, protsess lõpetatud!")
            # Otsi checkbox ID järgi ja kliki
            terms_checkbox = driver.find_element(By.ID, "acceptTermsAndConditionsCheckBox")

            # Hea tava: kontrolli, et see poleks juba klikitud
            if not terms_checkbox.is_selected():
                terms_checkbox.click()
            # 2. Vajuta "Buy" nuppu
            #buy_btn = driver.find_element(By.ID, "submit_3")
            #buy_btn.click()

            # See läheb täida_eurovignette funktsiooni lõppu (booking.finalinfotab lehel)
            try:
                print("Laadin alla PDF kinnituse...")
                time.sleep(30)
                # Sinu saadetud HTML-i põhjal on nupu ID submit_4
                pdf_nupp = wait.until(EC.element_to_be_clickable((By.ID, "submit_4")))
                pdf_nupp.click()

                # Ootame, et fail jõuaks kausta (tavaliselt 2-3 sek)
                time.sleep(3)
                print("PDF peaks nüüd kaustas olema.")
            except Exception as e:
                print(f"PDF nupu viga: {e}")

        except Exception as e:
            print(f"Viga Captcha käitlemisel: {e}")



        messagebox.showinfo("Success", "Eurovignette andmed sisestatud!")

    except Exception as e:
        print(f"Eurovignette viga: {e}")
        raise e


def vajuta_next(driver, wait, katsed=10):
    """
    Täiustatud nupu-vajutaja: otsib nii ID ('nextButton') kui ka
    teksti ('Next') järgi, et sobida erinevatele lehtedele.
    """
    print("Ootan Next nuppu...")
    time.sleep(2)

    for i in range(katsed):
        try:
            # 1. Proovime leida teksti 'Next' järgi (sobib uue kaardiga lehe jaoks)
            try:
                nupp = wait.until(EC.element_to_be_clickable((By.XPATH, "//button[contains(., 'Next')]")))
            except:
                # 2. Kui teksti järgi ei leidnud, proovime vana ID järgi
                nupp = wait.until(EC.element_to_be_clickable((By.ID, "nextButton")))

            # Kerime vaatevälja ja klikime JS-iga
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", nupp)
            time.sleep(0.5)

            # Kontrollime, kas nupp on hall/passiivne
            is_disabled = driver.execute_script("return arguments[0].disabled;", nupp)

            if not is_disabled:
                driver.execute_script("arguments[0].click();", nupp)
                print(f"Next nupp vajutatud katsel {i + 1}.")
                return True
            else:
                print(f"Katse {i + 1}: Nupp on veel passiivne. Ootan...")
                time.sleep(1.5)

        except Exception as e:
            print(f"Katse {i + 1} viga: Nuppu ei leitud või stale. Proovin uuesti...")
            time.sleep(1)

    return False


def täida_asukoht(driver, wait, index, linn):
    """Täidab algus- või lõpp-punkti asukoha järjekorra (index) alusel."""
    try:
        # Leiame kõik asukoha sisendid
        sisendid = wait.until(EC.presence_of_all_elements_located((By.CLASS_NAME, "ttm-input")))
        siht_väli = sisendid[index]

        # Kerime ja klikime
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", siht_väli)
        siht_väli.click()
        siht_väli.clear()

        # Sisestame linna nime
        for char in linn:
            siht_väli.send_keys(char)
            time.sleep(0.05)

        time.sleep(1.5)  # Ootame, et valikute nimekiri ilmuks
        siht_väli.send_keys(Keys.ARROW_DOWN)  # Valime esimese vaste
        siht_väli.send_keys(Keys.ENTER)
        print(f"Asukoht '{linn}' sisestatud välja nr {index}.")
        return True
    except Exception as e:
        print(f"Viga asukoha täitmisel: {e}")
        return False


def täida_stabiilselt(driver, wait, by, selector, väärtus, meetod="js"):
    """
    Universaalne täitja:
    meetod="js" -> Kiire JavaScript (Leht 2, 3)
    meetod="trükk" -> Aeglane trükkimine Reacti jaoks (Leht 5)
    """
    try:
        # Otsime elemendi ja kerime vaatesse
        element = wait.until(EC.element_to_be_clickable((by, selector)))
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
        time.sleep(0.1)

        if meetod == "trükk":
            # Aeglane meetod Reacti vormidele
            element.click()
            element.send_keys(Keys.CONTROL + "a")
            element.send_keys(Keys.BACKSPACE)
            for char in str(väärtus):
                element.send_keys(char)
                time.sleep(0.01)
            element.send_keys(Keys.TAB)
            print(f"Täidetud trükkides: {selector}")
        else:
            # Kiire JS meetod tehnilistele andmetele
            driver.execute_script(
                "arguments[0].value = arguments[1];"
                "arguments[0].dispatchEvent(new Event('input', { bubbles: true }));"
                "arguments[0].dispatchEvent(new Event('change', { bubbles: true }));",
                element, väärtus
            )
            print(f"Täidetud JS-iga: {selector}")

        return element
    except Exception as e:
        print(f"Viga välja {selector} täitmisel: {e}")
        return None


def täida_taani_uudne(driver, wait, row, auto_nr, algus_kp, lopp_kp, kellaaeg, alguskoht, loppkoht):
    """Uus Taani portaal - Parandatud loogika ja nupu-vajutused."""
    driver.get("https://kmt.vejafgifter.dk/en/buytoll/vehicle-search")

    # Näide, kuidas boti sees nüüd andmeid küsida:
    vin = row['VIN nr']
    mass = row['Lubatud täismass kg']
    co2 = row['CO2']
    riik_lyhend = row.get('riik', 'EST')  # See on see tulp, mille me lisasime


    try:
        # --- SAMM 0: KÜPSISTE BÄNNER ---
        try:
            cookie_xpath = "//button[contains(@id, 'AllowAll') or contains(text(), 'Allow all')]"
            cookie_btn = WebDriverWait(driver, 5).until(EC.element_to_be_clickable((By.XPATH, cookie_xpath)))
            cookie_btn.click()
            time.sleep(1)
        except:
            print("Küpsiste bännerit ei tulnud.")

        # --- SAMM 1: RIIGI VALIK (ActionChains meetod) ---
        # Leiame kasti üles
        riigi_valik = wait.until(EC.presence_of_element_located((By.ID, "mui-component-select-country")))
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", riigi_valik)
        time.sleep(0.5)

        print("Klikin riigi valiku lahti...")
        actions = ActionChains(driver)
        actions.move_to_element(riigi_valik).click().perform()

        # Ootame, kuni nimekiri (ul) ilmub ekraanile
        wait.until(EC.visibility_of_element_located((By.XPATH, "//ul[@role='listbox']")))
        time.sleep(0.5)

        # Riigi nime murendus
        # --- PARANDUS 1: Riigi nime leidmine ---
        # Kasutame .get(), et vältida KeyErrorit, ja täidame tühja lahtri 'EST'-ga
        riik_lyhend = row.get('riik', 'EST')
        if pd.isna(riik_lyhend) or str(riik_lyhend).strip() == "":
            riik_lyhend = "EST"

        riikide_murendus = {"EST": "Estonia", "LAT": "Latvia", "LTU": "Lithuania",
                            "FIN": "Finland", "SWE": "Sweden", "DEU": "Germany", "POL": "Poland"}

        leia_riik = riikide_murendus.get(str(riik_lyhend).upper().strip(), "Estonia")

        # Valime riigi nimekirjast (teksti täpne vastavus)
        print(f"Otsin nimekirjast: {leia_riik}")
        riigi_option = wait.until(
            EC.element_to_be_clickable((By.XPATH, f"//li[@role='option' and contains(., '{leia_riik}')]")))

        # Klikime riigile samuti hiire liigutusega
        actions.move_to_element(riigi_option).click().perform()
        time.sleep(0.5)

        # --- SAMM 2: NUMBRIMÄRK ---
        actions = ActionChains(driver)
        number_input = wait.until(EC.element_to_be_clickable((By.NAME, "numberPlate")))
        actions.move_to_element(number_input).click().perform()
        number_input.clear()
        number_input.send_keys(auto_nr.strip())

        # --- SAMM 3: JÄRGMINE (Step 1 -> 2) ---
        vajuta_next(driver, wait)

        # --- SAMM 4: TEINE LEHT (Sõiduki detailid) ---
        print("Leht 2: Täidan tehnilisi andmeid...")
        co2_valik = wait.until(EC.element_to_be_clickable((By.ID, "mui-component-select-ticket.co2Class")))
        actions.move_to_element(co2_valik).click().perform()

        co2_väärtus = str(row.get('CO2', '1')).strip()
        co2_option = wait.until(EC.element_to_be_clickable(
            (By.XPATH, f"//li[@role='option' and contains(., 'Class {co2_väärtus}')]")))
        co2_option.click()

        # VIN ja Mass (nimed peavad ühtima CSV päisega!)
        vin_input = wait.until(EC.presence_of_element_located((By.NAME, "ticket.vin")))
        vin_input.clear()
        vin_input.send_keys(str(row['VIN nr']))  # Muudetud nimi

        weight_input = wait.until(EC.presence_of_element_located((By.NAME, "ticket.weight")))
        weight_input.clear()
        weight_input.send_keys(str(row['Lubatud täismass kg']))  # Muudetud nimi

        checkbox = driver.find_element(By.ID, "informationCheckBox")
        if not checkbox.is_selected():
            driver.execute_script("arguments[0].click();", checkbox)

            # --- SAMM 4 LÕPP ---
            vajuta_next(driver, wait)

            # --- SAMM 5: KUUPÄEV JA KUU VAHETAMINE ---
            from datetime import datetime
            print(f"Leht 3: Valmistun valima: {algus_kp}")
            time.sleep(2)

            # 1. Analüüsime sisendkuupäeva
            soovitud_dt = datetime.strptime(algus_kp, "%d.%m.%Y")
            tana_dt = datetime.now()
            puhas_paev = str(soovitud_dt.day)

            try:
                # 2. Klikime kasti lahti
                date_input = wait.until(EC.element_to_be_clickable((By.XPATH, "//input[@placeholder='Select date']")))
                date_input.click()
                time.sleep(1.5)

                # 3. KUU VAHETAMINE (kui soovitud kuu on hilisem kui praegune)
                # Arvutame, mitu korda on vaja "Järgmine" nuppu vajutada
                kuude_vahe = (soovitud_dt.year - tana_dt.year) * 12 + (soovitud_dt.month - tana_dt.month)

                if kuude_vahe > 0:
                    print(f"Liigun {kuude_vahe} kuu(d) edasi...")
                    # Leiame "Next Month" nupu (tavaliselt nool paremale kalendri päises)
                    next_month_btn = wait.until(EC.element_to_be_clickable((By.XPATH, "//button[@title='Next month']")))
                    for _ in range(kuude_vahe):
                        next_month_btn.click()
                        time.sleep(0.8)

                # 4. PÄEVA VALIMINE
                leitud = False
                # Otsime ainult aktiivse kuu päevi (väldime hallis alas olevaid naaberkuu päevi)
                paevad = driver.find_elements(By.XPATH,
                                              "//button[@role='gridcell' and not(contains(@class, 'MuiPickersDay-dayOutsideMonth'))]")

                for p in paevad:
                    if p.text.strip() == puhas_paev:
                        driver.execute_script("arguments[0].click();", p)
                        print(f"Klikitud päevale: {puhas_paev}")
                        leitud = True
                        break

                if not leitud:
                    print(f"VIGA: Ei leidnud päeva {puhas_paev} kalendrist!")

                time.sleep(1)

                # --- SAMM 5 LÕPP: KELLAAEG (NOOL VASAKULE STRATEEGIA) ---
                print("Klikin ja liigutan kursori noolega tundide peale...")
                time.sleep(1.5)

                try:
                    time_input = wait.until(EC.presence_of_element_located((By.XPATH, "//input[@placeholder='HH:mm']")))
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", time_input)
                    time.sleep(1)

                    actions = ActionChains(driver)

                    # 1. Teeme topeltklõpsu (isegi kui see läheb minutite peale)
                    actions.move_to_element(time_input).double_click().perform()
                    time.sleep(0.3)

                    # 2. Vajutame 3 korda "Nool Vasakule"
                    # See on lollikindel viis viia kursor minutitelt tundide peale
                    print("Liigutan kursorit vasakule...")
                    for _ in range(3):
                        actions.send_keys(Keys.ARROW_LEFT).perform()
                        time.sleep(0.1)

                    # 3. Nüüd, kui oleme alguses, trükime 0001
                    print("Trükin " + kellaaeg)
                    for number in kellaaeg:
                        actions.send_keys(number).perform()
                        time.sleep(0.2)

                    time.sleep(1)
                    print("Kellaaeg 00:01 peaks olema sisestatud.")

                except Exception as e:
                    print(f"Viga noolega navigeerimisel: {e}")

                # --- LIIKUMINE JÄRGMISELE LEHELE ---
                time.sleep(1)
                vajuta_next(driver, wait)

            except Exception as e:
                print(f"Viga kuupäeva/kellaajaga: {e}")

            # --- SAMM 6: TEEKONNA MÄÄRAMINE (Leht 4) ---
            print("Leht 4: Määran teekonna...")
            time.sleep(2)

            # Täidame alguspunkti (index 0)
            täida_asukoht(driver, wait, 0, alguskoht)

            # Täidame lõpp-punkti (index 1)
            täida_asukoht(driver, wait, 1, loppkoht)

            time.sleep(2)  # Laseme kaardil teekonna välja arvutada

            #TEEKONNA kontroll.
            driver.save_screenshot('teekond_kaart.png')
            print("Teekonna ekraanitõmmis salvestatud.")
            with open("ootan_kaarti.txt", "w") as f:
                f.write("WAITING_CONFIRMATION")

            # 3. Jääme tsüklisse ootama, kuni sina vastad Telegramis
            while True:
                if os.path.exists("vastus_kaart.txt"):
                    with open("vastus_kaart.txt", "r") as f:
                        vastus = f.read().strip().upper()

                    # Kustutame vastuse faili kohe, et mitte tsüklisse jääda
                    if os.path.exists("vastus_kaart.txt"):
                        os.remove("vastus_kaart.txt")

                    if vastus == "STOP":
                        print("❌ Tellimus katkestatud kasutaja poolt.")
                        if os.path.exists("ootan_kaarti.txt"): os.remove("ootan_kaarti.txt")
                        driver.quit()
                        return

                    elif vastus in ["A", "B", "C"]:
                        print(f"🚀 Kasutaja valis Route {vastus}. Otsin lehelt...")
                        try:
                            # See XPath otsib üles õige kasti (trip-summary), kus sees on tekst "Route A" (või B või C)
                            xpath = f"//div[contains(@class, 'trip-summary') and .//span[text()='Route'] and contains(., '{vastus}')]"
                            route_box = wait.until(EC.element_to_be_clickable((By.XPATH, xpath)))

                            # Kerime elemendi nähtavale (igaks juhuks) ja klikime
                            driver.execute_script("arguments[0].scrollIntoView(true);", route_box)
                            time.sleep(0.5)
                            route_box.click()

                            print(f"✅ Klikitud Route {vastus} peale.")
                            if os.path.exists("ootan_kaarti.txt"): os.remove("ootan_kaarti.txt")
                            break  # VÄLJUME TSÜKLIST ja läheme Next nupu juurde
                        except Exception as e:
                            print(f"⚠️ Ei saanud Route {vastus} peale klikata: {e}")
                            # Võid siia lisada teavituse botile, et valik ebaõnnestus

                time.sleep(1)

            vajuta_next(driver, wait)

            # --- SAMM 7: KLIENDI ANDMED ---
            print("Leht 5: Täidan kliendi andmed...")
            time.sleep(1.5)

            # Kasutame 'name' atribuuti, sest see on nendes MUI väljades kõige täpsem
            täida_stabiilselt(driver, wait, By.NAME, "contactInformation.firstName", "SinuEesnimi", "trükk")
            täida_stabiilselt(driver, wait, By.NAME, "contactInformation.lastName", "SinuPerekonnanimi", "trükk")

            email = row.get('email', 'test@test.ee')  # Võtame CSV-st või kasutame asendus-maili
            täida_stabiilselt(driver, wait, By.NAME, "contactInformation.email", email, "trükk")
            täida_stabiilselt(driver, wait, By.NAME, "confirmEmail", email, "trükk")

            # Telefoninumber (suunakood on eraldi väli, hetkel täidame ainult numbri osa)
            # Kui soovid suunakoodi muuta, anna teada, see on 'autocomplete' tüüpi väli.
            täida_stabiilselt(driver, wait, By.NAME, "contactInformation.phone.number", "55555555", "trükk")

            # Pärast viimast välja (telefoninumbrit), tee üks klikk tühjale kohale
            driver.execute_script("document.body.click();")
            time.sleep(1)

            # Nüüd proovi vajutada Next
            vajuta_next(driver, wait)

            # --- SAMM 8: KAHEOSALINE SCREENSHOT ---
            print("Valmistan ette kaheosalist ekraanitõmmist...")
            time.sleep(2)  # Anna aega lehe täielikuks laadimiseks

            # 1. Muudame brauseri akna ülisuureks (näiteks 1920x2500)
            # See venitab Reacti vormi lahti ja toob peidetud osad nähtavale.
            driver.set_window_size(1920, 2500)
            time.sleep(1)  # Ootame hetke, et brauser jõuaks ümber häälestuda

            # 2. Kerime kõige üles ja teeme esimese pildi
            driver.execute_script("window.scrollTo(0, 0);")
            time.sleep(0.5)
            driver.save_screenshot("kinnitus_yldine.png")
            print("Esimene pilt (yldine) tehtud.")

            # 3. Kerime kõige alla (kasutades scrollHeight)
            # See sunnib kaardi ja kliendi andmed vaatevälja.
            driver.execute_script("window.scrollTo(0, document.body.parentNode.scrollHeight);")
            time.sleep(1)  # Ootame kerimist

            # 4. Teeme teise pildi (alumine osa)
            driver.save_screenshot("kinnitus_teekond.png")
            print("Teine pilt (teekond ja kliendi andmed) tehtud.")

    except Exception as e:
        print(f"Viga: {e}")
        messagebox.showwarning("Hoiatus", f"Automaatika takerdus: {e}")


import os
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager


def täida_vignette(riik_kood, auto_nr, algus_kp, lõpp_kp, kellaaeg, alguskoht, loppkoht):
    # --- 1. SEADISTAME ASUKOHA ---
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

    df = lae_andmed()
    if df is None: return

    auto = df[df['Auto nr'].str.upper() == auto_nr.upper().strip()]
    if auto.empty:
        print(f"Autot '{auto_nr}' ei leitud!")
        return

    row = auto.iloc[0]

    # --- 2. CHROME OPTIONS (PDF-i automaatseks salvestamiseks) ---
    chrome_options = Options()
    # See osa on VÄGA oluline, et PDF ei avaneks uues aknas, vaid salvestataks kohe kausta
    prefs = {
        "download.default_directory": BASE_DIR,  # Salvestab PDF-i samasse kausta, kus on skript
        "download.prompt_for_download": False,
        "download.directory_upgrade": True,
        "plugins.always_open_pdf_externally": True  # See sunnib PDF-i alla laadima, mitte brauseris avama
    }
    chrome_options.add_experimental_option("prefs", prefs)

    # Teenuse käivitamine koos uute seadetega
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)
    wait = WebDriverWait(driver, 20)

    try:
        if riik_kood.upper().strip() == "DK":
            täida_taani_uudne(driver, wait, row, auto_nr, algus_kp, lõpp_kp, kellaaeg, alguskoht, loppkoht)
        else:
            algus_veeb = algus_kp.replace('.', '/')
            lopp_veeb = lõpp_kp.replace('.', '/')

            print("Liigun Eurovignette portaali...")
            driver.get("https://www.eurovignettes.eu/portal/en/booking/booking")

            # Kutsume välja Eurovignette täitmise
            täida_eurovignette(driver, wait, row, auto_nr, algus_veeb, lopp_veeb, kellaaeg, alguskoht, loppkoht)

    except Exception as e:
        print(f"Boti viga: {e}")
    # driver.quit() # Kui soovid, et brauser pärast sulguks, pane see rida käima


def käivita_nupp():
    tekst = tekstikast.get("1.0", tk.END).strip()
    if not tekst:
        messagebox.showwarning("Hoiatus", "Kleebi WhatsAppi tekst kasti!")
        return

    try:
        # Teeme sõnastiku (kõik võtmed väikeste tähtedega)
        osad = {}
        for p in tekst.split(','):
            if ':' in p:
                võti, väärtus = p.split(':', 1)
                osad[võti.strip().lower()] = väärtus.strip()

        # Kutsume välja täida_vignette seitsme parameetriga
        # Kasutame .get(), et kui midagi on puudu, ei jookseks kood kokku
        täida_vignette(
            osad.get('country', 'DK'),
            osad.get('plate', ''),
            osad.get('start date', ''),
            osad.get('end date', ''),
            osad.get('starttime', '0000'),
            osad.get('from', ''),  # UUS: Alguspunkt
            osad.get('to', '')  # UUS: Lõpp-punkt,  country: SE, plate: 559SXW, start date: 26.03.2026, end date: 27.03.2026, startTime: 08:00, from: Padborg, to: Odense. SE 559SXW 26.04.2026 27.04.2026 08:00 Padborg Odense
        )

    except Exception as e:
        messagebox.showerror("Viga", f"Andmete lugemine ebaõnnestus!\nViga: {e}")

if __name__ == "__main__":
    # --- TKINTERI AKNA LOOMINE ---
    root = tk.Tk()
    root.title("Vignette Auto-Fill Bot v2.0")
    root.geometry("600x450")

    tk.Label(root, text="Kopeeri WhatsAppi tekst siia:", font=("Arial", 11, "bold")).pack(pady=10)

    tekstikast = scrolledtext.ScrolledText(root, height=8, width=70)
    tekstikast.pack(pady=10, padx=20)

    nupu_raam = tk.Frame(root)
    nupu_raam.pack(pady=20)

    start_nupp = tk.Button(nupu_raam, text="TÄIDA VIGNETTE", command=käivita_nupp,
                           bg="#25D366", fg="white", font=("Arial", 12, "bold"), padx=20, pady=10)
    start_nupp.pack()

    info_label = tk.Label(root, text="Toetab: DK (Uus süsteem), SE, NL, LU (Eurovignette)", fg="blue")
    info_label.pack()

    tk.Label(root, text="Veendu, et 'veod.csv' on .exe-ga samas kaustas.", fg="gray").pack(pady=5)

    root.mainloop()