from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.options import Options
import time
import json
import requests
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


def scrape_products(search_term):
    chrome_options = Options()
    chrome_options.set_capability('goog:loggingPrefs', {'performance': 'ALL'})

    driver = webdriver.Chrome(options=chrome_options)
    driver.get("https://vps6.sophatel.com:5301/searchResult?mode=p")

    try:
        logging.info(f"Searching for term: {search_term}")
        search_input = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, ".searchinput input"))
        )

        search_input.send_keys(search_term)
        search_input.send_keys(Keys.RETURN)

        time.sleep(5)

        logging.info("Retrieving initial API response")
        logs = driver.get_log('performance')
        initial_response = None
        for log in logs:
            message = json.loads(log['message'])['message']
            if 'Network.responseReceived' in message['method']:
                response = message['params'].get('response', {})
                if 'api/officielpharma/produit/search' in response.get('url', ''):
                    request_id = message['params']['requestId']
                    response_body = driver.execute_cdp_cmd('Network.getResponseBody', {'requestId': request_id})
                    initial_response = json.loads(response_body['body'])
                    logging.info("Initial API response retrieved successfully")
                    break

        if initial_response is None:
            logging.warning("No initial API response found.")
            return []

        logging.info(f"Initial response: {json.dumps(initial_response, indent=2)}")

        if isinstance(initial_response, list) and len(initial_response) > 0:
            search_term = initial_response[0]
            logging.info(f"Using first suggestion as search term: {search_term}")
        else:
            logging.warning("Unexpected initial response format. Using original search term.")

        all_products = []
        page = 0
        while page < 10:
            logging.info(f"Scraping page {page + 1}")
            url = f"https://vps6.sophatel.com:5301/api/officielpharma/produit/search"
            params = {
                "page": page,
                "size": 10,
                "libelle": search_term,
                "iscodebarre": "0",
                "mode": "p",
                "positionLibelle": "0"
            }
            response = requests.post(url, json=params)
            data = response.json()

            logging.info(f"Response for page {page + 1}: {json.dumps(data, indent=2)}")

            if isinstance(data, dict) and 'content' in data and isinstance(data['content'], list):
                products = data['content']
                if not products:
                    break
                all_products.extend(products)
                logging.info(f"Added {len(products)} products from page {page + 1}")
                page += 1
            else:
                logging.warning(f"Unexpected data structure in API response for page {page + 1}")
                break

        logging.info(f"Total products scraped: {len(all_products)}")
        return all_products

    except Exception as e:
        logging.error(f"An error occurred: {str(e)}", exc_info=True)
        return []

    finally:
        driver.quit()


if __name__ == "__main__":
    search_term = "DOLI"
    products = scrape_products(search_term)
    print(f"Found {len(products)} products:")
    for product in products:
        # print(json.dumps(product, indent=2))
        print(product.get('libelle', 'No libelle found'))
        print("-" * 50)