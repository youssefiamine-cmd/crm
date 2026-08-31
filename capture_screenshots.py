from playwright.sync_api import sync_playwright
import os
import time

def take_screenshots():
    os.makedirs('docs/screenshots', exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={'width': 1920, 'height': 1080})
        page = context.new_page()
        
        # 1. Login Page
        page.goto('http://localhost:8071/web?db=commercial_jaltest')
        page.wait_for_selector('input[name="login"]')
        page.screenshot(path='docs/screenshots/01_login.png')
        
        # Login
        try:
            page.fill('input[name="login"]', 'admin')
            page.fill('input[name="password"]', 'admin')
            page.click('button[type="submit"]')
            # Wait for main menu to load
            page.wait_for_selector('.o_app[data-menu-xmlid="commercial_jaltest.menu_commercial_jaltest_root"]', timeout=10000)
            time.sleep(1)
        except Exception as e:
            print(f"Error during login: {e}")
            
        # 2. Open App Menu and Click Commercial Jaltest
        try:
            page.goto('http://localhost:8071/odoo/commercial-jaltest')
            time.sleep(3)
            page.screenshot(path='docs/screenshots/02_dashboard.png')
        except Exception as e:
            print(f"Error at dashboard: {e}")

        # 3. Prospects List
        try:
            page.click('text="Prospects"')
            time.sleep(2)
            page.screenshot(path='docs/screenshots/03_prospects.png')
        except Exception as e:
            print(f"Error at prospects: {e}")

        # 4. Contacts (List)
        try:
            page.click('text="Contacts"')
            time.sleep(2)
            page.screenshot(path='docs/screenshots/04_contacts_list.png')
        except Exception as e:
            pass

        # 5. Deal Form (Open first record if exists)
        try:
            page.click('.o_data_cell')
            time.sleep(2)
            page.screenshot(path='docs/screenshots/05_deal_form.png')
        except Exception as e:
            print("No deal to open")

        # 6. Pipeline Kanban
        try:
            page.click('text="Pipeline"')
            time.sleep(2)
            page.screenshot(path='docs/screenshots/06_pipeline.png')
        except Exception as e:
            pass

        # 7. Products
        try:
            page.click('text="Produits"')
            time.sleep(2)
            page.screenshot(path='docs/screenshots/07_products.png')
        except Exception as e:
            pass
            
        print("Screenshots captured successfully.")
        browser.close()

if __name__ == '__main__':
    take_screenshots()
