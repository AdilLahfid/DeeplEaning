import time
import json
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys
from bs4 import BeautifulSoup
import requests
from selenium.common.exceptions import TimeoutException, NoSuchElementException


class ProductScraper:
    def __init__(self, base_url):
        self.base_url = base_url
        options = webdriver.ChromeOptions()
        options.add_argument('--headless')
        options.add_argument('--disable-gpu')
        options.add_argument('--no-sandbox')
        self.driver = webdriver.Chrome(options=options)
        self.wait = WebDriverWait(self.driver, 20)

    def search_products(self, query):
        self.driver.get(f"{self.base_url}/searchResult?mode=p")
        try:
            search_input = self.wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, ".searchinput input")))
            search_input.send_keys(query)
            search_button = self.wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "button[type='submit']")))
            search_button.click()
            time.sleep(5)
        except TimeoutException:
            print("Timed out waiting for search input or button")

    def get_products_on_page(self):
        try:
            products = self.wait.until(
                EC.presence_of_all_elements_located((By.CSS_SELECTOR, "app-custom-list-element")))
            return [{"name": product.find_element(By.CSS_SELECTOR, ".h6.norm-a").text.strip(),
                     "url": self.base_url + "/ficheProduit/" + product.find_element(By.CSS_SELECTOR,
                                                                                    ".h6.norm-a").get_attribute("id")}
                    for product in products]
        except TimeoutException:
            print("Timed out waiting for product elements")
            return []

    def get_product_details(self, product_url):
        self.driver.get(product_url)
        time.sleep(5)
        html = self.driver.page_source
        soup = BeautifulSoup(html, 'html.parser')

        details = {"url": product_url}

        # Debugging: Save HTML to file
        with open('debug_page.html', 'w', encoding='utf-8') as f:
            f.write(html)

        # Extract name
        name_elem = soup.select_one('.proddesc .field:contains("Nom") .value.font-semi-weight')
        if name_elem:
            details['name'] = name_elem.text.strip()
        else:
            print(f"Name not found for {product_url}")

        # Extract category
        category_elem = soup.select_one('.proddesc .field:contains("Catégorie") .value.font-semi-weight')
        if category_elem:
            details['category'] = category_elem.text.strip()
        else:
            print(f"Category not found for {product_url}")

        # Extract laboratory
        lab_elem = soup.select_one('.proddesc .field:contains("Laboratoire") .value.font-semi-weight')
        if lab_elem:
            details['laboratory'] = lab_elem.text.strip()
        else:
            print(f"Laboratory not found for {product_url}")

        # Extract form
        form_elem = soup.select_one('.card-body .field:contains("Forme galénique") .value.font-semi-weight')
        if form_elem:
            details['form'] = form_elem.text.strip()
        else:
            print(f"Form not found for {product_url}")

        # Alternative extraction method
        all_fields = soup.select('.field')
        for field in all_fields:
            label = field.contents[0].strip().rstrip(':') if field.contents else ''
            value = field.select_one('.value.font-semi-weight')
            if value:
                details[label] = value.text.strip()

        return details

    def scrape_products(self, search_query, max_pages=5):
        self.search_products(search_query)
        all_products = []
        page = 1

        while page <= max_pages:
            print(f"Scraping page {page}")
            products_on_page = self.get_products_on_page()

            for product in products_on_page:
                print(f"Scraping details for: {product['name']}")
                details = self.get_product_details(product['url'])
                all_products.append(details)
                time.sleep(2)

            try:
                next_button = self.wait.until(EC.presence_of_element_located(
                    (By.CSS_SELECTOR, "button.k-link.k-pager-nav[title='Go to the next page']")))
                if "k-state-disabled" in next_button.get_attribute("class"):
                    print("Reached last page")
                    break
                self.driver.execute_script("arguments[0].click();", next_button)
                time.sleep(5)
                page += 1
            except Exception as e:
                print(f"Error navigating to next page: {str(e)}")
                break

        return all_products

    def save_to_json(self, data, filename='products.json'):
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)

    def close(self):
        self.driver.quit()


if __name__ == "__main__":
    base_url = "https://vps6.sophatel.com:5301"
    scraper = ProductScraper(base_url)
    try:
        products = scraper.scrape_products("DOLIPRANE", max_pages=10)
        scraper.save_to_json(products)
        print(f"Scraped {len(products)} products and saved to products.json")
    except Exception as e:
        print(f"An error occurred: {str(e)}")
    finally:
        scraper.close()