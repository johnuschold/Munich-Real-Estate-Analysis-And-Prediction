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

class AddressScraper:
    def __init__(self):
        self.driver = None
        self.setup_selenium_driver()
    
    def setup_selenium_driver(self):
        """Selenium WebDriver einrichten"""
        try:
            chrome_options = Options()
            # Headless mode
            chrome_options.add_argument("--headless")
            chrome_options.add_argument("--no-sandbox")
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--disable-blink-features=AutomationControlled")
            chrome_options.add_argument("--disable-web-security")
            chrome_options.add_argument("--disable-features=VizDisplayCompositor")
            chrome_options.add_argument("--disable-extensions")
            chrome_options.add_argument("--disable-plugins")
            chrome_options.add_argument("--disable-images")
            chrome_options.add_argument("--disable-gpu")
            chrome_options.add_argument("--window-size=1920,1080")
            chrome_options.add_argument("--disable-blink-features=AutomationControlled")
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--no-first-run")
            chrome_options.add_argument("--no-default-browser-check")
            chrome_options.add_argument("--disable-background-timer-throttling")
            chrome_options.add_argument("--disable-backgrounding-occluded-windows")
            chrome_options.add_argument("--disable-renderer-backgrounding")
            chrome_options.add_argument("--disable-features=TranslateUI")
            chrome_options.add_argument("--disable-ipc-flooding-protection")
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)
            chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
            
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            logger.info("Headless Selenium WebDriver erfolgreich eingerichtet")
        except Exception as e:
            logger.error(f"Fehler beim Einrichten des WebDrivers: {e}")
            raise
    
    def extract_address_from_detail_page(self, url):
        """Extrahiert Adresse von der Detailseite"""
        try:
            logger.info(f"Besuche: {url}")
            self.driver.get(url)
            
            # Warte auf Seitenladung
            time.sleep(3)
            
            # Suche nach dem Adress-Element
            address_selectors = [
                'span[data-qa="is24-expose-address"]',
                '.address-block',
                '.address-block .block.font-nowrap.print-hide',
                '.address-block .zip-region-and-country',
                '[data-qa*="address"]',
                '.address-block .block',
                '.address-block .font-nowrap',
                '.address-block .print-hide',
                '.address-block .block.font-nowrap',
                '.address-block .block.print-hide',
                '.address-block .font-nowrap.print-hide'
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
            
            # Versuche zuerst, die erste Zeile zu extrahieren (enthält meist die Straße)
            lines = address_text.split('\n')
            if lines:
                first_line = lines[0].strip()
                logger.info(f"Erste Zeile: '{first_line}'")
                
                # Sehr einfaches Pattern: Alles bis zur ersten Zahl
                street_pattern = r'(.+?\s+\d+)'
                street_match = re.search(street_pattern, first_line)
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
            
            # Fallback: Verwende die ursprünglichen Patterns
            address_patterns = [
                r'([A-Za-zäöüßÄÖÜ\- ]+(?:straße|strasse|str\.|weg|platz|allee|ring|gasse|bogen|steig|gasse)\s+\d{1,4}[a-zA-Z]?)',
                r'([A-Za-zäöüßÄÖÜ\- ]+\s+\d{1,4}[a-zA-Z]?)',  # Allgemeiner Fallback
                r'([A-Za-zäöüßÄÖÜ\- ]+[,\s]+\d{1,4}[a-zA-Z]?)',  # Mit Komma
            ]
            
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
    

    
    def process_csv(self, input_file='munich_real_estate.csv', max_rows=5):
        """Verarbeitet die CSV-Datei und fügt fehlende Adressen hinzu"""
        try:
            # CSV einlesen
            df = pd.read_csv(input_file)
            logger.info(f"CSV geladen: {len(df)} Einträge")
            
            # Einträge ohne Adresse finden
            missing_addresses = df[df['adresse'].isna() | (df['adresse'] == '')]
            logger.info(f"Einträge ohne Adresse gefunden: {len(missing_addresses)}")
            
            if len(missing_addresses) == 0:
                logger.info("Alle Einträge haben bereits Adressen!")
                return
            
            # Limitiere auf die ersten max_rows Einträge (oder alle wenn max_rows=None)
            if max_rows is not None:
                missing_addresses = missing_addresses.head(max_rows)
                logger.info(f"Verarbeite die ersten {len(missing_addresses)} Einträge ohne Adresse")
            else:
                logger.info(f"Verarbeite alle {len(missing_addresses)} Einträge ohne Adresse")
            
            # Adressen für fehlende Einträge extrahieren
            updated_count = 0
            for index, row in missing_addresses.iterrows():
                if pd.notna(row['link']) and row['link'] != '':
                    logger.info(f"Verarbeite Eintrag {index + 1} (Zeile {index + 2} in CSV)")
                    
                    address = self.extract_address_from_detail_page(row['link'])
                    if address:
                        df.at[index, 'adresse'] = address
                        updated_count += 1
                        logger.info(f"Adresse hinzugefügt: {address}")
                    else:
                        # Wenn keine Adresse gefunden wurde, setze "None"
                        df.at[index, 'adresse'] = "None"
                        logger.info(f"Keine Adresse gefunden - setze 'None'")
                        
                    # Nach jeder Verarbeitung die CSV aktualisieren
                    df.to_csv(input_file, index=False, encoding='utf-8', quoting=0)
                    logger.info(f"CSV aktualisiert: {input_file}")
                    
                    # Browser schließen und neu öffnen für nächsten Eintrag
                    if self.driver:
                        self.driver.quit()
                        logger.info("Browser geschlossen für nächsten Eintrag")
                        time.sleep(2)
                        self.setup_selenium_driver()
                    
                    # Pause zwischen Requests
                    time.sleep(2)
                else:
                    logger.warning(f"Kein Link für Eintrag {index}")
                    # Auch hier "None" setzen wenn kein Link vorhanden
                    df.at[index, 'adresse'] = "None"
                    df.to_csv(input_file, index=False, encoding='utf-8', quoting=0)
                    
                    # Browser schließen und neu öffnen für nächsten Eintrag
                    if self.driver:
                        self.driver.quit()
                        logger.info("Browser geschlossen für nächsten Eintrag")
                        time.sleep(2)
                        self.setup_selenium_driver()
            
            logger.info(f"Fertig! Adressen hinzugefügt: {updated_count}/{len(missing_addresses)}")
            
        except Exception as e:
            logger.error(f"Fehler beim Verarbeiten der CSV: {e}")
        finally:
            if self.driver:
                self.driver.quit()
                logger.info("WebDriver geschlossen")

if __name__ == "__main__":
    scraper = AddressScraper()
    scraper.process_csv(max_rows=None)  # Process all missing addresses 