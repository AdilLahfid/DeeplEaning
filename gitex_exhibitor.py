from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup
import pandas as pd
import time
import random

# Set up Chrome (NOT headless for debugging)
options = Options()
# options.add_argument("--headless=new")  # Commented to see browser
options.add_argument("--window-size=1920,1080")
options.add_argument("--disable-blink-features=AutomationControlled")  # Try to avoid detection
options.add_experimental_option("excludeSwitches", ["enable-automation"])
options.add_experimental_option("useAutomationExtension", False)

driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)

# Set the user agent to appear more like a real browser
driver.execute_cdp_cmd("Network.setUserAgentOverride", {
    "userAgent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
})

url = "https://exhibitors.gitexafrica.com/gitex-africa-2025/Exhibitor"
driver.get(url)

# Give the page more time to load JS
print("Waiting for initial page load...")
time.sleep(5)

# Wait for the exhibitor items to load
wait = WebDriverWait(driver, 20)
wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "div.item.col-12.list-group-item")))


# Function to get current number of exhibitor cards
def get_current_count():
    return len(driver.find_elements(By.CSS_SELECTOR, "div.item.col-12.list-group-item"))


# Try to find and click a "Show All" button if it exists
try:
    show_all_buttons = driver.find_elements(By.XPATH,
                                            "//button[contains(text(), 'Show All') or contains(text(), 'View All')]")
    if show_all_buttons:
        for button in show_all_buttons:
            if button.is_displayed():
                print("Found 'Show All' button, clicking it...")
                driver.execute_script("arguments[0].click();", button)
                time.sleep(5)
except Exception as e:
    print(f"No 'Show All' button found: {e}")


# Function to try different scrolling techniques
def try_scrolling_techniques():
    # Technique 1: Scroll to bottom
    driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
    time.sleep(2)

    # Technique 2: Scroll in smaller increments
    height = driver.execute_script("return document.body.scrollHeight")
    for i in range(1, 10):
        driver.execute_script(f"window.scrollTo(0, {height * i / 10});")
        time.sleep(0.5)

    # Technique 3: Use keyboard to scroll
    body = driver.find_element(By.TAG_NAME, "body")
    for _ in range(5):
        body.send_keys(Keys.PAGE_DOWN)
        time.sleep(0.5)

    # Technique 4: Click at bottom of page to focus, then scroll
    try:
        actions = ActionChains(driver)
        actions.move_to_element_with_offset(body, 0, height - 100)
        actions.click()
        actions.perform()
        time.sleep(1)
        body.send_keys(Keys.END)
    except:
        pass


# Scroll down to load more content
print("Starting to scroll to load all exhibitors...")
previous_count = 0
max_attempts = 100  # Increased max attempts
attempts = 0
no_change_count = 0
target_count = 1000  # Set a target count based on your expectation

while attempts < max_attempts:
    # Try different scrolling techniques
    try_scrolling_techniques()

    # Check if we need to click a "Load More" button
    try:
        # Try multiple possible button selectors
        load_more_buttons = driver.find_elements(By.XPATH,
                                                 "//button[contains(text(), 'Load More') or contains(@class, 'load-more') or contains(@id, 'loadMore')]")

        if not load_more_buttons:
            load_more_buttons = driver.find_elements(By.CSS_SELECTOR,
                                                     ".load-more, #btnLoadMore, button.btn-load-more, .more-results, .show-more")

        if load_more_buttons:
            for button in load_more_buttons:
                if button.is_displayed() and button.is_enabled():
                    print(f"Clicking '{button.text}' button...")
                    driver.execute_script("arguments[0].scrollIntoView(true);", button)
                    time.sleep(1)
                    driver.execute_script("arguments[0].click();", button)
                    time.sleep(3)
    except Exception as e:
        print(f"Note: No 'Load More' button found or error: {e}")

    # Get current count
    current_count = get_current_count()
    print(f"Current exhibitor count: {current_count}")

    # Check if we've loaded all content
    if current_count > previous_count:
        previous_count = current_count
        no_change_count = 0
    else:
        no_change_count += 1
        # If count hasn't changed for 5 consecutive attempts, try a more aggressive approach
        if no_change_count == 5:
            print("Trying more aggressive scrolling...")
            # Refresh the page and try again
            driver.refresh()
            time.sleep(5)
        # If still no change after 10 attempts, we're probably done
        elif no_change_count >= 10:
            print("No new exhibitors loaded after 10 attempts. Assuming all content is loaded.")
            break

    # If we've reached our target, we can stop
    if current_count >= target_count:
        print(f"Reached target count of {target_count} exhibitors.")
        break

    attempts += 1

    # Add small random delays to appear more human-like
    time.sleep(random.uniform(1.0, 3.0))

print(f"Finished scrolling. Found {previous_count} exhibitors.")

# Extract data from the page
soup = BeautifulSoup(driver.page_source, "html.parser")
cards = soup.find_all("div", class_="item col-12 list-group-item")
data = []

print(f"Parsing {len(cards)} exhibitor cards...")
for card in cards:
    try:
        name = card.find("h4", class_="heading").get_text(strip=True) if card.find("h4", class_="heading") else ""

        # Extract stand info
        stand_info_p = card.select_one("div.web > p")
        stand_info = stand_info_p.get_text(strip=True) if stand_info_p else ""

        # Extract country
        country_span = card.select_one("div.web > p > span")
        country = country_span.get_text(strip=True) if country_span else ""

        # Extract description
        description_p = card.select_one("p.list-group-item-text > span")
        description_text = description_p.get_text(strip=True) if description_p else ""

        # Extract keywords/sectors
        sectors = [li.get_text(strip=True) for li in card.select("ul.sector_block li")]
        keywords = ", ".join(sectors)

        data.append({
            "Name": name,
            "Reference Stand": stand_info,
            "Country": country,
            "Description": description_text,
            "Keywords": keywords
        })
    except Exception as e:
        print(f"⚠️ Error parsing card: {e}")

# Close the browser
driver.quit()

# Export data
if data:
    df = pd.DataFrame(data)
    df.to_csv("gitex_exhibitors_complete.csv", index=False, encoding='utf-8-sig')
    print(f"✅ Exported {len(df)} exhibitors to 'gitex_exhibitors_complete.csv'")
else:
    print("❌ No data was collected")
