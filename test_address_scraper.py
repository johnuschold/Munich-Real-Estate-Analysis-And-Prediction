import pandas as pd
import requests
from bs4 import BeautifulSoup
import time
import logging
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import re

# Logging konfigurieren
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class TestAddressScraper:
    def __init__(self):
        self.driver = None
        self.setup_selenium_driver()
    
    def setup_selenium_driver(self):
        """Selenium WebDriver einrichten"""
        try:
            chrome_options = Options()
            chrome_options.add_argument("--no-sandbox")
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--disable-blink-features=AutomationControlled")
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)
            chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
            
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            logger.info("Selenium WebDriver erfolgreich eingerichtet")
        except Exception as e:
            logger.error(f"Fehler beim Einrichten des WebDrivers: {e}")
            raise
    
    def extract_address_from_detail_page(self, url):
        """Extrahiert Adresse von der Detailseite"""
        try:
            logger.info(f"Besuche: {url}")
            self.driver.get(url)
            
            # Einfache Wartezeit für manuelle Captcha-Lösung
            print("\n🤖 CAPTCHA ERKANNT!")
            print("Bitte löse das Captcha im Browser-Fenster.")
            print("Warte 30 Sekunden für manuelle Lösung...")
            time.sleep(30)
            
            # Warte auf Seitenladung
            time.sleep(3)
            
            # Suche nach dem Adress-Element
            address_selectors = [
                'span[data-qa="is24-expose-address"]',
                '.address-block',
                '.address-block .block.font-nowrap.print-hide',
                '.address-block .zip-region-and-country',
                '[data-qa*="address"]'
            ]
            
            address_text = ""
            for selector in address_selectors:
                try:
                    element = self.driver.find_element(By.CSS_SELECTOR, selector)
                    address_text = element.text.strip()
                    if address_text:
                        logger.info(f"Adresse gefunden mit Selector '{selector}': {address_text}")
                        break
                    else:
                        logger.info(f"Selector '{selector}' gefunden, aber leerer Text")
                except Exception as e:
                    logger.info(f"Selector '{selector}' nicht gefunden: {e}")
                    continue
            
            if not address_text:
                logger.warning("Keine Adresse gefunden")
                return None
            
            # Extrahiere Straße und Hausnummer aus der Adresse
            # Suche nach verschiedenen Adress-Formaten
            address_patterns = [
                r'([A-Za-zäöüßÄÖÜ\- ]+(?:straße|strasse|str\.|weg|platz|allee|ring|gasse|bogen|steig|gasse)\s+\d{1,4}[a-zA-Z]?)',
                r'([A-Za-zäöüßÄÖÜ\- ]+\s+\d{1,4}[a-zA-Z]?)',  # Allgemeiner Fallback
                r'([A-Za-zäöüßÄÖÜ\- ]+[,\s]+\d{1,4}[a-zA-Z]?)',  # Mit Komma
            ]
            
            # Debug: Zeige die gefundene Adresse
            logger.info(f"Gefundene Adresse: '{address_text}'")
            
            # Versuche zuerst, die erste Zeile zu extrahieren (enthält meist die Straße)
            lines = address_text.split('\n')
            if lines:
                first_line = lines[0].strip()
                logger.info(f"Erste Zeile: '{first_line}'")
                logger.info(f"Erste Zeile (repr): {repr(first_line)}")
                
                # Sehr einfaches Pattern: Alles bis zur ersten Zahl
                street_pattern = r'(.+?\s+\d+)'
                street_match = re.search(street_pattern, first_line)
                logger.info(f"Street pattern test: '{street_pattern}' on '{first_line}' -> {street_match}")
                if street_match:
                    extracted_address = street_match.group(1).strip().rstrip(',')
                    logger.info(f"Straße gefunden: {extracted_address}")
                    
                    # Suche nach PLZ in der zweiten Zeile
                    if len(lines) > 1:
                        second_line = lines[1].strip()
                        logger.info(f"Zweite Zeile: '{second_line}'")
                        
                        # PLZ Pattern: 5-stellige Zahl
                        plz_pattern = r'(\d{5})'
                        plz_match = re.search(plz_pattern, second_line)
                        if plz_match:
                            extracted_plz = plz_match.group(1)
                            logger.info(f"PLZ gefunden: {extracted_plz}")
                            logger.info(f"✅ Vollständige Adresse: {extracted_address}, PLZ: {extracted_plz}")
                            return f"{extracted_address}, {extracted_plz}"
                        else:
                            logger.info("Keine PLZ in zweiter Zeile gefunden")
                    
                    return extracted_address
                else:
                    logger.info("Keine Straße in erster Zeile gefunden, verwende Fallback")
            
            # Fallback: Verwende die ursprünglichen Patterns
            for pattern in address_patterns:
                address_match = re.search(pattern, address_text)
                if address_match:
                    extracted_address = address_match.group(1).strip()
                    # Entferne Komma am Ende
                    extracted_address = extracted_address.rstrip(',')
                    logger.info(f"Extrahiert: {extracted_address}")
                    return extracted_address
            
            logger.warning(f"Keine Straße in Adresse gefunden: {address_text}")
            return None
            
        except Exception as e:
            logger.error(f"Fehler beim Extrahieren der Adresse: {e}")
            return None
    
    def wait_for_all_captchas(self):
        """Wartet auf alle Captchas und löst sie manuell"""
        max_captcha_attempts = 5
        captcha_count = 0
        
        while captcha_count < max_captcha_attempts:
            if self.is_captcha_page():
                captcha_count += 1
                print(f"\n🤖 CAPTCHA #{captcha_count} ERKANNT!")
                print("=" * 50)
                print("Bitte löse das Captcha im Browser-Fenster.")
                print("Der Scraper wartet auf dich...")
                print("=" * 50)
                
                success = self.wait_for_captcha_solution()
                if not success:
                    return False
                
                print("✅ Captcha erfolgreich gelöst!")
                time.sleep(3)
                
                # Prüfe ob Session noch aktiv ist
                try:
                    self.driver.current_url
                except:
                    print("❌ Browser-Session verloren nach Captcha!")
                    return False
            else:
                break
        
        if captcha_count > 0:
            print(f"🎉 Alle {captcha_count} Captchas erfolgreich gelöst!")
        return True
    
    def wait_for_captcha_solution(self, timeout=180):
        """Wartet auf die Lösung eines einzelnen Captchas"""
        start_time = time.time()
        while time.time() - start_time < timeout:
            if not self.is_captcha_page():
                return True
            time.sleep(3)
            remaining = int(timeout - (time.time() - start_time))
            print(f"⏳ Wartezeit: {int(time.time() - start_time)}s / {timeout}s (noch {remaining}s)")
        return False
    
    def is_captcha_page(self):
        """Prüft ob eine Captcha-Seite angezeigt wird"""
        try:
            page_source = self.driver.page_source.lower()
            current_url = self.driver.current_url.lower()
            title = self.driver.title.lower()
            
            captcha_indicators = [
                "ich bin kein roboter", "captcha", "awswaf-captcha", "imperva",
                "security check", "verification", "robot", "automation"
            ]
            
            for indicator in captcha_indicators:
                if indicator in page_source or indicator in current_url or indicator in title:
                    return True
            
            # Prüfe auf spezifische Captcha-Elemente
            try:
                captcha_elements = self.driver.find_elements(By.TAG_NAME, "awswaf-captcha")
                if captcha_elements:
                    return True
            except:
                pass
            
            return False
        except:
            return False
    
    def test_row_15(self, input_file='munich_real_estate.csv'):
        """Testet nur Zeile 14 (Index 13)"""
        try:
            # CSV einlesen
            df = pd.read_csv(input_file)
            logger.info(f"CSV geladen: {len(df)} Einträge")
            
            # Zeile 14 (Index 13) auswählen
            if len(df) < 14:
                logger.error("CSV hat weniger als 14 Zeilen!")
                return
            
            row = df.iloc[13]  # Index 13 = Zeile 14
            logger.info(f"Teste Zeile 14:")
            logger.info(f"  Preis: {row['preis']}")
            logger.info(f"  Aktuelle Adresse: '{row['adresse']}'")
            logger.info(f"  Link: {row['link']}")
            
            if pd.notna(row['link']) and row['link'] != '':
                logger.info("Starte Adress-Extraktion...")
                
                address = self.extract_address_from_detail_page(row['link'])
                if address:
                    logger.info(f"✅ Adresse gefunden: {address}")
                    # Zeige was passiert wäre (ohne zu speichern)
                    logger.info(f"Würde setzen: df.at[13, 'adresse'] = '{address}'")
                else:
                    logger.info("❌ Keine Adresse gefunden")
                    logger.info("Würde setzen: df.at[13, 'adresse'] = 'None'")
            else:
                logger.warning("Kein Link in Zeile 14")
            
        except Exception as e:
            logger.error(f"Fehler beim Testen: {e}")
        finally:
            if self.driver:
                self.driver.quit()
                logger.info("WebDriver geschlossen")

if __name__ == "__main__":
    scraper = TestAddressScraper()
    scraper.test_row_15() 