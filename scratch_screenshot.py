from playwright.sync_api import sync_playwright
import os

def take_screenshot():
    os.makedirs('docs/screenshots', exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto('http://localhost:8071/web?db=commercial_jaltest')
        page.screenshot(path='docs/screenshots/login_test.png')
        print("Screenshot saved to docs/screenshots/login_test.png")
        browser.close()

if __name__ == '__main__':
    take_screenshot()
