from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
import time

def send_whatsapp_message_selenium(driver, phone_number, firstname, lastname, username, password):
    message = (
        f"*Bonjour, Dr. {firstname} {lastname}*.\n\n"
        "Voici vos identifiants à utiliser pour accéder à votre plateforme de gestion des achats groupés \"*LaCentralePharma*\".\n\n"
        "*Vos identifiants :*\n\n"
        f"*Nom d'utilisateur :* {username}\n"
        f"*Mot de passe :* {password}\n"
        "*Lien de la plateforme :* https://lacentralepharma.ma/\n"
    )

    url = f"https://web.whatsapp.com/send?phone={phone_number}&text={message}"
    driver.get(url)
    time.sleep(10)  # Wait for page to load

    try:
        send_button = driver.find_element(By.XPATH, "//span[@data-icon='send']")
        send_button.click()
        time.sleep(5)
    except Exception as e:
        print(f"Failed to send message to {phone_number}: {e}")

if __name__ == "__main__":
    options = Options()
    options.add_experimental_option("debuggerAddress", "127.0.0.1:9222")
    driver = webdriver.Chrome(options=options)

    contacts = [
        {'phone_number': '+212677873819', 'firstname': 'John', 'lastname': 'Doe',
         'username': 'johndoe123', 'password': 'password123'},
        {'phone_number': '+212708831564', 'firstname': 'Jane', 'lastname': 'Smith',
         'username': 'janesmith456', 'password': 'password456'},
    ]

    for contact in contacts:
        send_whatsapp_message_selenium(driver, **contact)

    driver.quit()
