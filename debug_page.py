from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup
import time

def analyze_page_structure():
    # Selenium Setup
    chrome_options = Options()
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option('useAutomationExtension', False)
    chrome_options.add_argument("--window-size=1920,1080")
    
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)
    
    try:
        # Seite laden
        url = "https://www.immobilienscout24.de/Suche/de/bayern/muenchen/wohnung-mieten"
        print(f"Loading: {url}")
        driver.get(url)
        
        # Warten
        time.sleep(5)
        
        # Page Source analysieren
        soup = BeautifulSoup(driver.page_source, 'html.parser')
        
        print("=== PAGE ANALYSIS ===")
        print(f"Title: {soup.title.string if soup.title else 'No title'}")
        
        # Alle divs mit 'result' im class-Attribut suchen
        result_divs = soup.find_all('div', class_=lambda x: x and 'result' in str(x).lower())
        print(f"\nFound {len(result_divs)} divs with 'result' in class")
        
        # Alle article-Tags suchen
        articles = soup.find_all('article')
        print(f"Found {len(articles)} article tags")
        
        # Alle Links suchen
        links = soup.find_all('a', href=True)
        print(f"Found {len(links)} links")
        
        # Immobilien-Links filtern
        property_links = [link for link in links if '/expose/' in link['href']]
        print(f"Found {len(property_links)} property links")
        
        if property_links:
            print("\nFirst 3 property links:")
            for i, link in enumerate(property_links[:3]):
                print(f"{i+1}. {link.get_text(strip=True)[:50]}... -> {link['href']}")
        
        # Verschiedene Selektoren testen
        selectors_to_test = [
            'div[data-qa="resultlist-item"]',
            'div.resultlist-item',
            'article.resultlist-item',
            'div[class*="result"]',
            'div[class*="listing"]',
            'div[class*="property"]',
            'article[class*="result"]',
            'li[class*="result"]'
        ]
        
        print("\n=== SELECTOR TESTING ===")
        for selector in selectors_to_test:
            elements = soup.select(selector)
            print(f"{selector}: {len(elements)} elements")
        
        # Speichere HTML für manuelle Analyse
        with open('page_source.html', 'w', encoding='utf-8') as f:
            f.write(driver.page_source)
        print("\nPage source saved to 'page_source.html'")
        
    finally:
        driver.quit()

if __name__ == "__main__":
    analyze_page_structure() 