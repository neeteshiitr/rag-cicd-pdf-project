
import os

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
SELENIUM_URL = os.getenv("SELENIUM_URL")


@pytest.fixture(scope="module")
def driver():
    opts = Options()

    for argument in (
        "--headless=new",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--window-size=1280,900",
    ):
        opts.add_argument(argument)

    if SELENIUM_URL:
        browser = webdriver.Remote(
            command_executor=SELENIUM_URL,
            options=opts,
        )
    else:
        browser = webdriver.Chrome(options=opts)

    yield browser
    browser.quit()


def ask(driver, question):
    driver.get(BASE_URL)

    box = WebDriverWait(driver, 10).until(
        EC.presence_of_element_located((By.ID, "question"))
    )

    box.clear()
    box.send_keys(question)
    driver.find_element(By.ID, "ask").click()

    WebDriverWait(driver, 15).until(
        lambda browser: browser.find_element(
            By.ID, "answer"
        ).text not in ("", "Thinking...")
    )

    return driver.find_element(By.ID, "answer").text


def test_title(driver):
    driver.get(BASE_URL)
    assert "RAG" in driver.title


def test_answer_and_sources(driver):
    answer = ask(driver, "What is Prometheus used for?")

    assert len(answer) > 20

    sources = driver.find_elements(
        By.CSS_SELECTOR, "#sources li"
    )

    assert len(sources) > 0, "Expected at least one source to be displayed."


def test_unknown_question(driver):
    answer = ask(driver, "zxqv blorf quux")
    assert "don't know" in answer.lower()
