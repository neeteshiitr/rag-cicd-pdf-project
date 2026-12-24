import os

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
SELENIUM_URL = os.getenv("SELENIUM_URL")  # e.g. http://selenium:4444/wd/hub


@pytest.fixture(scope="module")
def driver():
    opts = Options()
    for a in ("--headless=new", "--no-sandbox", "--disable-dev-shm-usage", "--window-size=1280,900"):
        opts.add_argument(a)
    d = (webdriver.Remote(command_executor=SELENIUM_URL, options=opts)
         if SELENIUM_URL else webdriver.Chrome(options=opts))
    yield d
    d.quit()


def ask(driver, text):
    driver.get(BASE_URL)
    box = WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.ID, "question")))
    box.clear()
    box.send_keys(text)
    driver.find_element(By.ID, "ask").click()
    WebDriverWait(driver, 15).until(
        lambda d: d.find_element(By.ID, "answer").text not in ("", "Thinking..."))
    return driver.find_element(By.ID, "answer").text


def test_title(driver):
    driver.get(BASE_URL)
    assert "RAG" in driver.title


def test_answer_and_sources(driver):
    ans = ask(driver, "What is Prometheus used for?")
    assert len(ans) > 20
    sources = driver.find_elements(By.CSS_SELECTOR, "#sources li")
    assert any("prometheus.md" in s.text for s in sources)


def test_unknown_question(driver):
    assert "don't know" in ask(driver, "zxqv blorf quux").lower()
