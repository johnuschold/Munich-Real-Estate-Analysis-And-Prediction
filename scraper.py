import requests
import time
import random
import pandas as pd
from bs4 import BeautifulSoup
from fake_useragent import UserAgent
import json
from urllib.parse import urljoin, urlparse
import logging
import re
from datetime import datetime
import hashlib
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager
import threading

# Logging konfigurieren
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class MunichRealEstateScraper:
    def __init__(self, max_listings=None, use_selenium=True, use_proxies=False):
        self.session = requests.Session()
        self.ua = UserAgent()
        self.base_url = "https://www.immobilienscout24.de"
        self.data = []
        self.max_listings = max_listings
        self.request_count = 0
        self.last_request_time = 0
        self.use_selenium = use_selenium
        self.use_proxies = use_proxies
        self.driver = None
        self.proxy_list = []
        
        # Proxy-Liste (kostenlose Proxies - für Produktion sollten bezahlte Proxies verwendet werden)
        if self.use_proxies:
            self.proxy_list = [
                # Hier können Proxies hinzugefügt werden
                # Format: "http://user:pass@ip:port" oder "http://ip:port"
            ]
        
        # Erweiterte Anti-Bot Maßnahmen
        self.session.headers.update({
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.9',
            'Accept-Language': 'de-DE,de;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
            'Sec-Fetch-User': '?1',
            'Cache-Control': 'max-age=0',
            'DNT': '1',
        })
    
    def get_random_delay(self, min_delay=2, max_delay=8):
        """Zufällige Verzögerung zwischen Requests - erhöht für bessere Tarnung"""
        return random.uniform(min_delay, max_delay)
    
    def get_human_like_delay(self):
        """Menschlich wirkende Verzögerung basierend auf Request-Anzahl"""
        base_delay = random.uniform(3, 7)
        # Längere Pausen nach mehreren Requests
        if self.request_count > 10:
            base_delay += random.uniform(5, 15)
        if self.request_count > 20:
            base_delay += random.uniform(10, 30)
        return base_delay
    
    def setup_selenium_driver(self):
        """Selenium WebDriver mit Anti-Detection-Optionen einrichten"""
        if self.driver:
            return self.driver
            
        chrome_options = Options()
        
        # Anti-Detection-Optionen
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        # User-Agent setzen
        user_agent = self.ua.random
        chrome_options.add_argument(f'--user-agent={user_agent}')
        
        # Window-Größe
        chrome_options.add_argument("--window-size=1920,1080")
        
        # Proxy verwenden falls aktiviert
        if self.use_proxies and self.proxy_list:
            proxy = random.choice(self.proxy_list)
            chrome_options.add_argument(f'--proxy-server={proxy}')
        
        # Weitere Optionen für bessere Tarnung
        chrome_options.add_argument("--disable-extensions")
        chrome_options.add_argument("--disable-plugins")
        chrome_options.add_argument("--disable-images")  # Schneller laden
        chrome_options.add_argument("--disable-javascript")  # Falls möglich
        
        try:
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            
            # JavaScript ausführen um WebDriver zu verstecken
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            
            logger.info("Selenium WebDriver erfolgreich eingerichtet")
            return self.driver
            
        except Exception as e:
            logger.error(f"Fehler beim Einrichten des Selenium WebDrivers: {e}")
            return None
    
    def get_random_proxy(self):
        """Zufälligen Proxy aus der Liste auswählen"""
        if self.proxy_list:
            return random.choice(self.proxy_list)
        return None
    
    def update_headers(self):
        """User-Agent und andere Header aktualisieren"""
        # Realistische User-Agents für Desktop-Browser
        desktop_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Edge/120.0.0.0'
        ]
        
        user_agent = random.choice(desktop_agents)
        
        # Zusätzliche Header für bessere Tarnung
        additional_headers = {
            'User-Agent': user_agent,
            'Referer': self.base_url,
            'X-Requested-With': 'XMLHttpRequest',
            'X-Forwarded-For': f"{random.randint(1,255)}.{random.randint(1,255)}.{random.randint(1,255)}.{random.randint(1,255)}",
        }
        
        # Manchmal zusätzliche Header hinzufügen
        if random.random() > 0.5:
            additional_headers['Accept'] = 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8'
        
        self.session.headers.update(additional_headers)
    
    def safe_request(self, url, max_retries=5):
        """Request mit erweiterten Anti-Bot Maßnahmen und Retry-Logic"""
        # Selenium verwenden falls aktiviert
        if self.use_selenium:
            return self.selenium_request(url)
        
        # Requests mit Proxy-Unterstützung
        for attempt in range(max_retries):
            try:
                # Menschlich wirkende Verzögerung
                current_time = time.time()
                time_since_last = current_time - self.last_request_time
                if time_since_last < 2:  # Mindestens 2 Sekunden zwischen Requests
                    time.sleep(2 - time_since_last)
                
                self.update_headers()
                delay = self.get_human_like_delay()
                time.sleep(delay)
                
                # Proxy verwenden falls aktiviert
                proxies = None
                if self.use_proxies and self.proxy_list:
                    proxy = self.get_random_proxy()
                    if proxy:
                        proxies = {'http': proxy, 'https': proxy}
                
                # Session-Cookies beibehalten
                if not self.session.cookies:
                    # Erstmal die Hauptseite besuchen
                    logger.info("Visiting main page first...")
                    main_response = self.session.get(self.base_url, timeout=15, proxies=proxies)
                    time.sleep(random.uniform(2, 5))
                
                response = self.session.get(url, timeout=15, proxies=proxies)
                self.request_count += 1
                self.last_request_time = time.time()
                
                # Response analysieren
                if response.status_code == 200:
                    # Prüfen ob wir eine Captcha-Seite bekommen haben
                    if 'captcha' in response.text.lower() or 'robot' in response.text.lower():
                        logger.warning("Captcha detected! Waiting longer...")
                        time.sleep(random.uniform(60, 120))
                        continue
                    
                    logger.info(f"Successfully fetched: {url}")
                    return response
                    
                elif response.status_code == 429:  # Rate Limited
                    wait_time = random.uniform(30, 60)
                    logger.warning(f"Rate limited. Waiting {wait_time:.1f} seconds...")
                    time.sleep(wait_time)
                    continue
                    
                elif response.status_code == 403:  # Blocked
                    wait_time = random.uniform(60, 180)
                    logger.warning(f"Access forbidden. Waiting {wait_time:.1f} seconds...")
                    time.sleep(wait_time)
                    continue
                    
                elif response.status_code == 401:  # Unauthorized
                    logger.warning("Unauthorized access. Trying with different approach...")
                    # Session zurücksetzen
                    self.session = requests.Session()
                    self.update_headers()
                    time.sleep(random.uniform(30, 60))
                    continue
                    
            except requests.RequestException as e:
                logger.error(f"Request failed (attempt {attempt + 1}): {e}")
                time.sleep(self.get_random_delay(10, 20))
        
        logger.error(f"Failed to fetch {url} after {max_retries} attempts")
        return None
    
    def selenium_request(self, url):
        """Request mit Selenium WebDriver und manueller Captcha-Lösung"""
        try:
            driver = self.setup_selenium_driver()
            if not driver:
                logger.error("Selenium WebDriver konnte nicht eingerichtet werden")
                return None
            
            logger.info(f"Loading page with Selenium: {url}")
            
            # Seite laden
            driver.get(url)
            
            # Warten bis Seite geladen ist
            WebDriverWait(driver, 20).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            
            # Kontinuierlich auf Captchas prüfen und warten
            captcha_success = self.wait_for_all_captchas(driver)
            
            if not captcha_success:
                logger.error("Captcha-Lösung fehlgeschlagen")
                return None
            
            # Zusätzliche Wartezeit für dynamische Inhalte
            time.sleep(random.uniform(3, 8))
            
            # Page Source extrahieren (mit Fehlerbehandlung)
            try:
                page_source = driver.page_source
            except Exception as e:
                logger.error(f"Fehler beim Extrahieren der Page Source: {e}")
                return None
            
            # Response-Objekt simulieren
            class MockResponse:
                def __init__(self, content, status_code=200, url=url):
                    self.content = content.encode('utf-8')
                    self.status_code = status_code
                    self.url = url
                    self.text = content
            
            return MockResponse(page_source)
            
        except TimeoutException:
            logger.error(f"Timeout beim Laden der Seite: {url}")
            return None
        except Exception as e:
            logger.error(f"Selenium error: {e}")
            return None
    
    def wait_for_all_captchas(self, driver):
        """Wartet auf alle Captchas und löst sie manuell"""
        max_total_wait = 600  # 10 Minuten insgesamt
        start_time = time.time()
        captcha_count = 0
        
        while time.time() - start_time < max_total_wait:
            try:
                # Prüfen ob Captcha-Seite angezeigt wird
                if self.is_captcha_page(driver):
                    captcha_count += 1
                    print(f"\n🤖 CAPTCHA #{captcha_count} ERKANNT!")
                    print("="*50)
                    print("Bitte löse das Captcha im Browser-Fenster.")
                    print("Der Scraper wartet auf dich...")
                    print("="*50)
                    
                    # Warten bis dieses Captcha gelöst ist
                    if not self.wait_for_captcha_solution(driver):
                        print("❌ Timeout bei Captcha-Lösung")
                        return False
                    
                    print(f"✅ Captcha #{captcha_count} erfolgreich gelöst!")
                    
                    # Längere Pause nach Captcha-Lösung
                    print("⏳ Warte auf Seitenladung...")
                    time.sleep(5)
                    
                    # Prüfe ob wir noch auf einer Captcha-Seite sind
                    if self.is_captcha_page(driver):
                        print("⚠️ Noch auf Captcha-Seite - warte weiter...")
                        time.sleep(10)
                    
                    # Nach Captcha-Lösung zur ursprünglichen URL zurückkehren
                    print("🔄 Kehre zur ursprünglichen URL zurück...")
                    try:
                        original_url = driver.current_url
                        driver.get(original_url)
                        time.sleep(5)
                        print(f"✅ Zurück auf: {driver.current_url}")
                    except Exception as e:
                        logger.error(f"Fehler beim Zurückkehren zur URL: {e}")
                        # Fallback: Seite neu laden
                        driver.refresh()
                        time.sleep(5)
                
                else:
                    # Kein Captcha mehr - wir sind durch!
                    if captcha_count > 0:
                        print(f"🎉 Alle {captcha_count} Captchas erfolgreich gelöst!")
                    return True
                
            except Exception as e:
                logger.error(f"Fehler beim Warten auf Captcha: {e}")
                time.sleep(5)
        
        print("❌ Timeout: Zu viele Captchas oder zu lange Wartezeit")
        return False
    
    def wait_for_captcha_solution(self, driver):
        """Wartet auf die Lösung eines einzelnen Captchas"""
        max_wait_time = 180  # 3 Minuten pro Captcha
        start_time = time.time()
        
        while time.time() - start_time < max_wait_time:
            try:
                # Prüfen ob wir noch auf der Captcha-Seite sind
                if not self.is_captcha_page(driver):
                    return True
                
                # Alle 3 Sekunden prüfen
                time.sleep(3)
                
                # Fortschritt anzeigen
                elapsed = int(time.time() - start_time)
                remaining = max_wait_time - elapsed
                print(f"⏳ Wartezeit: {elapsed}s / {max_wait_time}s (noch {remaining}s)")
                
            except Exception as e:
                logger.error(f"Fehler beim Warten auf Captcha-Lösung: {e}")
                break
        
        return False
    
    def is_captcha_page(self, driver):
        """Prüft ob eine Captcha-Seite angezeigt wird"""
        try:
            # Verschiedene Indikatoren für Captcha-Seite
            captcha_indicators = [
                "Ich bin kein Roboter",
                "captcha",
                "awswaf-captcha",
                "robot-logo.svg",
                "waf-captcha",
                "imperva"
            ]
            
            page_source = driver.page_source.lower()
            title = driver.title.lower()
            current_url = driver.current_url.lower()
            
            # Prüfe URL, Title und Page Source
            for indicator in captcha_indicators:
                if (indicator.lower() in page_source or 
                    indicator.lower() in title or 
                    indicator.lower() in current_url):
                    return True
            
            # Zusätzliche Prüfung für Captcha-Elemente
            try:
                captcha_elements = driver.find_elements(By.TAG_NAME, "awswaf-captcha")
                if captcha_elements:
                    return True
            except:
                pass
            
            return False
        except Exception as e:
            logger.error(f"Fehler bei Captcha-Erkennung: {e}")
            return False
    

    
    def extract_listing_data_from_overview(self, listing_soup):
        """Extrahiert Daten direkt von der Übersichtsseite"""
        data = {
            'adresse': '',
            'preis': '',
            'preis_min': '',
            'preis_max': '',
            'preis_bereich': '',
            'flaeche': '',
            'flaeche_min': '',
            'flaeche_max': '',
            'flaeche_bereich': '',
            'zimmer': '',
            'plz': '',
            'link': '',
            'seite': ''
        }
        try:
            import re
            # Link zum Objekt extrahieren
            link_elem = None
            link_selectors = [
                'a[data-qa="resultlist-item-title"]',
                'a.resultlist-item-title',
                'a[href*="/expose/"]',
                'a[data-testid*="title"]',
                'a[class*="title"]',
                'a[class*="link"]'
            ]
            
            for selector in link_selectors:
                link_elem = listing_soup.select_one(selector)
                if link_elem and link_elem.get('href'):
                    break
            
            if link_elem and link_elem.get('href'):
                link_href = link_elem['href']
                if link_href.startswith('/'):
                    data['link'] = self.base_url + link_href
                else:
                    data['link'] = link_href
            
            # Gesamten Listing-Text holen
            all_text = listing_soup.get_text(separator=' ', strip=True)
            # 1. Preis: Suche nach dem Preis-Element
            price_elem = listing_soup.find('dd', class_='display-inline font-body-medium-bold color-text-default')
            if price_elem:
                price_text = price_elem.get_text(strip=True)
                # Suche nach Preis-Bereich (z.B. "644.900 - 1.049.900 €")
                price_match = re.search(r'(\d{1,3}(?:[\.,]\d{3})*(?:,\d{2})?)\s*-\s*(\d{1,3}(?:[\.,]\d{3})*(?:,\d{2})?)', price_text)
                if price_match:
                    # Preis-Bereich gefunden
                    price1 = price_match.group(1).replace('.', '').replace(',', '.')
                    price2 = price_match.group(2).replace('.', '').replace(',', '.')
                    data['preis_min'] = str(float(price1))
                    data['preis_max'] = str(float(price2))
                    data['preis_bereich'] = f"{price_match.group(1)} - {price_match.group(2)} €"
                    data['preis'] = str(max(float(price1), float(price2))) + ' €'  # Höchster Preis
                else:
                    # Einzelner Preis
                    price_match = re.search(r'(\d{1,3}(?:[\.,]\d{3})*(?:,\d{2})?)', price_text)
                    if price_match:
                        price_val = price_match.group(1).replace('.', '').replace(',', '.')
                        data['preis'] = price_val + ' €'
                        data['preis_min'] = price_val
                        data['preis_max'] = price_val
                        data['preis_bereich'] = price_match.group(1) + ' €'
            
            # 2. Fläche: Suche nach dem Flächen-Element
            area_elem = listing_soup.find_all('dd', class_='display-inline font-body-medium-bold color-text-default')
            for elem in area_elem:
                area_text = elem.get_text(strip=True)
                if 'm²' in area_text:
                    # Suche nach Flächen-Bereich (z.B. "65,75 - 108,40 m²")
                    area_match = re.search(r'(\d{1,3}(?:[\.,]\d{1,2})?)\s*-\s*(\d{1,3}(?:[\.,]\d{1,2})?)', area_text)
                    if area_match:
                        # Flächen-Bereich gefunden
                        area1 = area_match.group(1).replace(',', '.')
                        area2 = area_match.group(2).replace(',', '.')
                        data['flaeche_min'] = str(float(area1))
                        data['flaeche_max'] = str(float(area2))
                        data['flaeche_bereich'] = f"{area_match.group(1)} - {area_match.group(2)} m²"
                        data['flaeche'] = str(max(float(area1), float(area2))) + ' m²'  # Größte Fläche
                    else:
                        # Einzelne Fläche
                        area_match = re.search(r'(\d{1,3}(?:[\.,]\d{1,2})?)', area_text)
                        if area_match:
                            area_val = area_match.group(1).replace(',', '.')
                            data['flaeche'] = area_val + ' m²'
                            data['flaeche_min'] = area_val
                            data['flaeche_max'] = area_val
                            data['flaeche_bereich'] = area_match.group(1) + ' m²'
                    break
            # 3. Zimmer: Zahl vor "Zi." oder "Zimmer"
            zimmer_match = re.search(r'(\d{1,2}(?:[\.,]\d)?) ?Zi\.|(\d{1,2}(?:[\.,]\d)?) ?Zimmer', all_text)
            if zimmer_match:
                z = zimmer_match.group(1) or zimmer_match.group(2)
                data['zimmer'] = z.replace(',', '.')
            # 4. Adresse: Suche nach dem spezifischen Adress-Element
            address_elem = listing_soup.find('div', {'data-testid': 'hybridViewAddress'})
            if address_elem:
                address_text = address_elem.get_text(strip=True)
                logger.debug(f"Found address element: {address_text}")
                
                # Extrahiere Straße und Hausnummer (verbesserte Regex)
                address_patterns = [
                    r'([A-Za-zäöüßÄÖÜ\- ]+(?:straße|strasse|str\.|weg|platz|allee|ring|gasse|bogen|steig|gasse)\s+\d{1,4}[a-zA-Z]?)',
                    r'([A-Za-zäöüßÄÖÜ\- ]+\s+\d{1,4}[a-zA-Z]?)',  # Fallback für andere Straßentypen
                ]
                
                for pattern in address_patterns:
                    address_match = re.search(pattern, address_text)
                    if address_match:
                        data['adresse'] = address_match.group(1).strip()
                        break
                
                # Extrahiere PLZ
                plz_match = re.search(r'8[01]\d{3}', address_text)
                if plz_match:
                    data['plz'] = plz_match.group()
            else:
                # Fallback: Suche im gesamten Text nach verschiedenen Adress-Formaten
                address_patterns = [
                    r'([A-Za-zäöüßÄÖÜ\- ]+(?:straße|strasse|str\.|weg|platz|allee|ring|gasse|bogen|steig|gasse)\s+\d{1,4}[a-zA-Z]?)',
                    r'(\d{5}\s+[A-Za-zäöüßÄÖÜ\- ]+)',  # PLZ + Stadtteil
                    r'([A-Za-zäöüßÄÖÜ\- ]+\s+\d{1,4}[a-zA-Z]?)',  # Allgemeiner Fallback
                ]
                
                for pattern in address_patterns:
                    address_match = re.search(pattern, all_text)
                    if address_match:
                        data['adresse'] = address_match.group(1).strip()
                        break
            # 5. PLZ aus Adresse (optional, falls vorhanden)
            plz_match = re.search(r'8[01]\d{3}', all_text)
            if plz_match:
                data['plz'] = plz_match.group()
        except Exception as e:
            logger.error(f"Error extracting data from overview: {e}")
        return data
    
    def extract_listing_data(self, listing_soup):
        """Extrahiert Daten aus einem einzelnen Inserat (Detail-Seite)"""
        data = {
            'adresse': '',
            'preis': '',
            'flaeche': '',
            'zimmer': '',
            'baujahr': '',
            'etage': '',
            'plz': '',
            'stadtteil': ''
        }
        
        try:
            # Adresse
            address_elem = listing_soup.find('div', {'data-qa': 'expose-address'})
            if address_elem:
                data['adresse'] = address_elem.get_text(strip=True)
            
            # Preis
            price_elem = listing_soup.find('dd', {'data-qa': 'is24-price'})
            if price_elem:
                data['preis'] = price_elem.get_text(strip=True)
            
            # Fläche
            area_elem = listing_soup.find('dd', {'data-qa': 'is24-living-space'})
            if area_elem:
                data['flaeche'] = area_elem.get_text(strip=True)
            
            # Zimmer
            rooms_elem = listing_soup.find('dd', {'data-qa': 'is24-number-of-rooms'})
            if rooms_elem:
                data['zimmer'] = rooms_elem.get_text(strip=True)
            
            # Weitere Details aus Kriterien-Liste
            criteria_list = listing_soup.find_all('dl', class_='is24-details')
            for dl in criteria_list:
                dts = dl.find_all('dt')
                dds = dl.find_all('dd')
                
                for dt, dd in zip(dts, dds):
                    key = dt.get_text(strip=True).lower()
                    value = dd.get_text(strip=True)
                    
                    if 'baujahr' in key:
                        data['baujahr'] = value
                    elif 'etage' in key:
                        data['etage'] = value
            
            # PLZ und Stadtteil aus Adresse extrahieren
            if data['adresse']:
                # Einfache Regex für PLZ (München: 80xxx-81xxx)
                import re
                plz_match = re.search(r'8[01]\d{3}', data['adresse'])
                if plz_match:
                    data['plz'] = plz_match.group()
                
                # Stadtteil nach PLZ suchen
                parts = data['adresse'].split(',')
                if len(parts) >= 2:
                    data['stadtteil'] = parts[-2].strip()
        
        except Exception as e:
            logger.error(f"Error extracting data: {e}")
        
        return data
    
    def scrape_search_results(self, search_url, max_pages=5):
        """Durchsucht Suchergebnisseiten mit erweiterten Anti-Bot Maßnahmen"""
        page = 1
        
        while page <= max_pages:
            # URL mit Paginierung
            if '?' in search_url:
                current_url = f"{search_url}&pagenumber={page}"
            else:
                current_url = f"{search_url}?pagenumber={page}"
                
            logger.info(f"Scraping page {page}: {current_url}")
            
            response = self.safe_request(current_url)
            if not response:
                logger.error(f"Failed to fetch page {page}")
                break
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Verschiedene Selektoren für Listings versuchen
            listings = []
            
            # Moderne ImmobilienScout24 Selektoren - nur Haupt-Listings
            selectors_to_try = [
                'div[data-qa="resultlist-item"]',
                'div.resultlist-item',
                'article.resultlist-item',
                'div[class*="result"]',
                'div[class*="listing"]',
                'div[class*="property"]',
                'article[class*="result"]',
                'li[class*="result"]',
                'div[data-testid*="result"]',
                'div[data-testid*="listing"]',
                'div[class*="search-result"]',
                'div[class*="search-listing"]'
            ]
            
            for selector in selectors_to_try:
                try:
                    elements = soup.select(selector)
                    if elements:
                        # Filtere nur Haupt-Listings (nicht Unterelemente)
                        main_listings = []
                        for elem in elements:
                            # Prüfe ob es ein Haupt-Listing ist (enthält Adress-Element)
                            if elem.find('div', {'data-testid': 'hybridViewAddress'}):
                                main_listings.append(elem)
                        
                        if main_listings:
                            listings = main_listings
                            logger.info(f"Found {len(listings)} main listings with selector: {selector}")
                            break
                except Exception as e:
                    continue
            
            # Fallback: Suche nach Links zu Immobilien-Inseraten
            if not listings:
                logger.info("Trying to find listings by property links...")
                property_links = soup.find_all('a', href=lambda x: x and '/expose/' in x)
                if property_links:
                    logger.info(f"Found {len(property_links)} property links")
                    # Erstelle Dummy-Listing-Objekte für die Links
                    for link in property_links:
                        dummy_div = soup.new_tag('div')
                        dummy_div.append(link)
                        listings.append(dummy_div)
            
            if not listings:
                logger.warning("Could not find any listings. Page structure might have changed.")
                # Debug: Speichere HTML für Analyse
                with open(f'debug_page_{int(time.time())}.html', 'w', encoding='utf-8') as f:
                    f.write(soup.prettify())
                logger.info("Debug HTML saved for analysis")
                break
            
            logger.info(f"Found {len(listings)} listings on page {page}")
            
            for listing in listings:
                # Extrahiere Daten direkt von der Übersichtsseite
                listing_data = self.extract_listing_data_from_overview(listing)
                listing_data['seite'] = page  # Seitenzahl hinzufügen
                
                if listing_data and any(listing_data.values()):  # Nur hinzufügen wenn Daten vorhanden
                    self.data.append(listing_data)
                    current_count = len(self.data)
                    logger.info(f"Extracted from overview: {listing_data.get('adresse', 'Unknown')} - {listing_data.get('preis', 'Unknown')} (Total: {current_count})")
                    
                    if self.max_listings and len(self.data) >= self.max_listings:
                        logger.info(f"Reached max_listings={self.max_listings}. Stopping.")
                        return
            
            # Nach jeder Seite speichern (Backup)
            if self.data:
                self.save_to_csv('munich_real_estate.csv')
                logger.info(f"Data saved after page {page} with {len(self.data)} listings")
            
            page += 1
            # Längere Pause zwischen Seiten
            time.sleep(self.get_random_delay(5, 15))
    

    
    def save_to_csv(self, filename='munich_real_estate.csv'):
        """Speichert gesammelte Daten als CSV"""
        if self.data:
            df = pd.DataFrame(self.data)
            df.to_csv(filename, index=False, encoding='utf-8')
            logger.info(f"Saved {len(self.data)} listings to {filename}")
        else:
            logger.warning("No data to save")
    
    def cleanup(self):
        """Cleanup-Ressourcen freigeben"""
        if self.driver:
            try:
                self.driver.quit()
                logger.info("Selenium WebDriver geschlossen")
            except Exception as e:
                logger.error(f"Fehler beim Schließen des WebDrivers: {e}")
    
    def run_scraper(self):
        """Hauptfunktion zum Starten des Scrapers"""
        # München Kaufwohnungen URL (aktuelle Struktur)
        munich_search_url = (
            "https://www.immobilienscout24.de/Suche/de/bayern/muenchen/"
            "wohnung-kaufen"
        )
        
        logger.info("Starting Munich real estate scraper...")
        try:
            self.scrape_search_results(munich_search_url, max_pages=200)  # Erhöht auf 200 Seiten
            self.save_to_csv()
        finally:
            self.cleanup()
        
        return self.data

# Verwendung
if __name__ == "__main__":
    # Scraper mit Selenium und optional Proxies starten
    scraper = MunichRealEstateScraper(
        max_listings=None,  # Alle Inserate sammeln (keine Begrenzung)
        use_selenium=True,  # Selenium verwenden
        use_proxies=False   # Proxies deaktiviert (kann später aktiviert werden)
    )
    
    data = scraper.run_scraper()
    
    print(f"Collected {len(data)} listings")
    
    # Erste 5 Einträge anzeigen
    if data:
        df = pd.DataFrame(data)
        print("\nFirst 5 listings:")
        print(df.head())
        
        # Grundlegende Statistiken
        print(f"\nDataset info:")
        print(f"Total listings: {len(df)}")
        print(f"Unique addresses: {df['adresse'].nunique()}")
        print(f"Price range: {df['preis'].value_counts().head()}")