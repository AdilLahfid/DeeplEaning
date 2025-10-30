from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import time
import string
import pandas as pd

# Use WebDriverManager
service = Service(ChromeDriverManager().install())

# Initialize the Chrome driver
driver = webdriver.Chrome(service=service)


url = "https://officielpharma.ma/searchResult?mode=p"

# Function to save products to Excel
def save_to_excel(products_list):
    print("Saving products to Excel...")
    df = pd.DataFrame(products_list, columns=["Product Name", "Price"])
    df.to_excel('scraped_products.xlsx', index=False)
    print("Products saved to Excel successfully.")

# Function to scrape products on a page
def scrape_products():
    print("Scraping products on the current page...")
    products = []
    product_elements = driver.find_elements(By.CSS_SELECTOR, ".card_produit")
    print(f"Found {len(product_elements)} products on this page.")
    for product in product_elements:
        try:
            name = product.find_element(By.CSS_SELECTOR, ".norm-a").text
            price = product.find_element(By.CSS_SELECTOR, ".col-md-2").text
            print(f"Found product: {name} - {price}")
            products.append((name, price))
        except Exception as e:
            print(f"Error scraping product: {e}")
    return products

# Function to handle pagination
def handle_pagination():
    print("Handling pagination...")
    products = []
    page_number = 1
    while True:
        print(f"Scraping page {page_number}...")
        products += scrape_products()
        try:
            next_button = driver.find_element(By.CSS_SELECTOR, ".k-i-arrow-e")
            next_button.click()
            print(f"Moving to page {page_number + 1}...")
            page_number += 1
            time.sleep(2)
        except:
            print("No more pages to scrape.")
            break
    return products

# Main function to iterate over letters and scrape all products
def scrape_all_products():
    all_products = []
    driver.get(url)
    time.sleep(3)

    for letter in string.ascii_uppercase:
        print(f"Starting to scrape products starting with: {letter}")

        # Find search input, clear it, and enter the letter
        search_input = driver.find_element(By.CSS_SELECTOR, "input[placeholder='Recherche']")
        search_input.clear()
        search_input.send_keys(letter)
        print(f"Entered letter: {letter} in the search field.")

        # Find and click the search button
        search_button = driver.find_element(By.CSS_SELECTOR, ".Btn-button-hver")
        search_button.click()
        print("Clicked the search button.")
        time.sleep(2)

        # Handle pagination and scrape all products for the current letter
        products_for_letter = handle_pagination()
        print(f"Scraped {len(products_for_letter)} products starting with '{letter}'.")
        all_products += products_for_letter

    return all_products

# Start scraping
try:
    print("Starting the scraping process...")
    all_scraped_products = scrape_all_products()
    print(f"Total products scraped: {len(all_scraped_products)}")
    save_to_excel(all_scraped_products)
finally:
    driver.quit()
    print("WebDriver closed.")