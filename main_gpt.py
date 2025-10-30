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
        soup = BeautifulSoup(self.driver.page_source, 'html.parser')

        details = {"url": product_url}

        # Extract the name
        name_element = soup.select_one('.value.font-semi-weight')
        if name_element:
            details["name"] = name_element.text.strip()

        # Extract category
        category_element = soup.select_one('div.field:contains("Catégorie") .value.font-semi-weight')
        if category_element:
            details["category"] = category_element.text.strip()

        # Extract laboratory
        lab_element = soup.select_one('div.field:contains("Laboratoire") .value.font-semi-weight')
        if lab_element:
            details["laboratory"] = lab_element.text.strip()

        # Extract galenic form
        form_element = soup.select_one('div.field:contains("Forme galénique") .value.font-semi-weight')
        if form_element:
            details["galenic_form"] = form_element.text.strip()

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

            # Handle pagination
            try:
                next_button = self.wait.until(EC.element_to_be_clickable(
                    (By.CSS_SELECTOR, "button.k-link.k-pager-nav[title='Go to the next page']")))

                # Check if the button is disabled (indicating no more pages)
                if "k-state-disabled" in next_button.get_attribute("class"):
                    print("Reached the last page or the button is disabled.")
                    break

                next_button.click()
                time.sleep(5)
                page += 1

            except (NoSuchElementException, TimeoutException):
                print("No next page button found or not clickable, stopping pagination.")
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
        products = scraper.scrape_products("DOLIPRANE", max_pages=5)
        scraper.save_to_json(products)
        print(f"Scraped {len(products)} products and saved to products.json")
    except Exception as e:
        print(f"An error occurred: {str(e)}")
    finally:
        scraper.close()
