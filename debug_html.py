import pandas as pd
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager
import time

def debug_html_structure():
    """Debug-Skript um die HTML-Struktur zu analysieren"""
    
    # WebDriver einrichten
    chrome_options = Options()
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)
    
    try:
        # CSV einlesen und Zeile 14 nehmen
        df = pd.read_csv('munich_real_estate.csv')
        row = df.iloc[13]  # Zeile 14
        url = row['link']
        
        print(f"Besuche: {url}")
        driver.get(url)
        
        # Einfache Wartezeit für manuelle Captcha-Lösung
        print("\n🤖 CAPTCHA ERKANNT!")
        print("Bitte löse das Captcha im Browser-Fenster.")
        print("Warte 30 Sekunden für manuelle Lösung...")
        time.sleep(30)
        
        print("\n=== HTML-STRUKTUR ANALYSE ===")
        
        # Suche nach verschiedenen Adress-Elementen
        selectors_to_test = [
            '.address-block',
            '.address-block .block.font-nowrap.print-hide',
            '.address-block .zip-region-and-country',
            'span[data-qa="is24-expose-address"]',
            '[data-qa*="address"]',
            '.zip-region-and-country',
            '[class*="address"]',
            '[class*="adresse"]'
        ]
        
        for selector in selectors_to_test:
            try:
                elements = driver.find_elements(By.CSS_SELECTOR, selector)
                print(f"\nSelector: {selector}")
                print(f"Gefunden: {len(elements)} Elemente")
                for i, elem in enumerate(elements[:3]):  # Zeige nur die ersten 3
                    text = elem.text.strip()
                    print(f"  Element {i+1}: '{text}'")
            except Exception as e:
                print(f"  Fehler: {e}")
        
        # Zeige auch die gesamte Seitenquelle für manuelle Analyse
        print("\n=== SEITENQUELLE (erste 2000 Zeichen) ===")
        page_source = driver.page_source
        print(page_source[:2000])
        
        # Speichere die vollständige HTML-Datei
        with open('debug_page.html', 'w', encoding='utf-8') as f:
            f.write(page_source)
        print("\nVollständige HTML-Datei gespeichert: debug_page.html")
        
        # Warte auf Benutzer-Input vor dem Schließen
        input("\nDrücke Enter um das Browser-Fenster zu schließen...")
        
    except Exception as e:
        print(f"Fehler: {e}")
    finally:
        driver.quit()

if __name__ == "__main__":
    debug_html_structure() 