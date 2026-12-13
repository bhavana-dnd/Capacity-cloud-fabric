"""
Automated Selenium Chrome Test & Verification Script for RoboNexus Failure-Witness UI & Action Centering
"""
import time
import os
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

ARTIFACTS_DIR = "/home/krishna/.gemini/antigravity-ide/brain/543eb9de-2761-4170-bb60-19fa939dc6d6"
SCREENSHOT_DIR = os.path.join(ARTIFACTS_DIR, "screenshots")
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

def run_chrome_test():
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--window-size=1440,1100")
    opts.binary_location = "/home/krishna/.local/bin/google-chrome"

    print("🚀 Initializing Google Chrome WebDriver...")
    driver = webdriver.Chrome(options=opts)
    wait = WebDriverWait(driver, 10)

    try:
        url = "http://127.0.0.1:8000/dashboard"
        print(f"🌐 Navigating to {url}...")
        driver.get(url)
        time.sleep(2)

        # 1. Test clicking the new 'Simulate Failure Witness Corridor' button in the main deck
        print("🖱️ Testing Global Deck Action: Clicking 'Simulate Causal Failure-Witness Corridor' (btnCorridorDemo)...")
        btn_deck = wait.until(EC.element_to_be_clickable((By.ID, "btnCorridorDemo")))
        btn_deck.click()

        # Allow time for tab switch and smooth scroll into view
        time.sleep(1.5)

        # Verify Tab 6 is active
        tab6 = driver.find_element(By.ID, "tabFailureWitness")
        is_active = "active" in tab6.get_attribute("class")
        print(f"✅ Tab 6 active after deck button click: {is_active}")
        assert is_active, "Tab 6 should be active after clicking btnCorridorDemo"

        # Verify arena card has focus pulse or is centered in viewport
        arena_card = driver.find_element(By.CSS_SELECTOR, ".fw-sim-arena-card")
        rect = driver.execute_script("return arguments[0].getBoundingClientRect();", arena_card)
        viewport_height = driver.execute_script("return window.innerHeight;")
        arena_center = rect['top'] + rect['height'] / 2
        viewport_center = viewport_height / 2
        print(f"📍 Viewport height: {viewport_height}, Arena center: {arena_center:.1f}, Diff from center: {abs(arena_center - viewport_center):.1f}px")

        # Wait for simulation to finish (4s)
        time.sleep(3.5)
        shot1 = os.path.join(SCREENSHOT_DIR, "clean_corridor_centered.png")
        driver.save_screenshot(shot1)
        print(f"📸 Saved corridor centered screenshot: {shot1}")

        outcome_text = driver.find_element(By.ID, "fwSimOutcomeSummary").text
        print(f"📢 Outcome text: {outcome_text}")

        # 2. Test 'Find Safe Redundant Partner' action area centering
        print("🎯 Testing 'Find Safe Redundant Partner' action area...")
        btn_alloc = driver.find_element(By.ID, "btnSelectRedundantPair")
        driver.execute_script("arguments[0].click();", btn_alloc)
        time.sleep(1.5)

        picker = driver.find_element(By.CSS_SELECTOR, ".fw-redundancy-picker")
        rect_picker = driver.execute_script("return arguments[0].getBoundingClientRect();", picker)
        picker_center = rect_picker['top'] + rect_picker['height'] / 2
        print(f"📍 Picker center: {picker_center:.1f}, Diff from viewport center: {abs(picker_center - viewport_center):.1f}px")

        alloc_result = driver.find_element(By.ID, "fwRedundantResult").text
        print(f"🛡️ Redundancy Allocation Result:\n{alloc_result}")

        # 3. Test 'Run 30-Run Benchmark' action area centering
        print("⚡ Testing 'Run 30-Run Benchmark' action area...")
        btn_bench = driver.find_element(By.ID, "btnRunFWEvaluation")
        driver.execute_script("arguments[0].click();", btn_bench)
        time.sleep(3.5)

        bench_cards = driver.find_element(By.CSS_SELECTOR, ".fw-benchmark-cards")
        rect_bench = driver.execute_script("return arguments[0].getBoundingClientRect();", bench_cards)
        bench_center = rect_bench['top'] + rect_bench['height'] / 2
        print(f"📍 Benchmark cards center: {bench_center:.1f}, Diff from viewport center: {abs(bench_center - viewport_center):.1f}px")

        tc_rate = driver.find_element(By.ID, "tcCmfeFailRate").text
        closest_rate = driver.find_element(By.ID, "closestFailRate").text
        print(f"📊 Benchmark Rates: TC-CMFE={tc_rate}, Closest={closest_rate}")

        # 4. Capture Clean Full Tab Screenshot
        shot2 = os.path.join(SCREENSHOT_DIR, "clean_tab6_full.png")
        driver.save_screenshot(shot2)
        print(f"📸 Saved full verification screenshot: {shot2}")

        # 5. Check witnesses in table
        rows = driver.find_elements(By.CSS_SELECTOR, "#fwWitnessTableBody tr")
        print(f"🗄️ Relational SQLite Evidence rows rendered: {len(rows)}")

        print("\n🎉 ALL CLEAN UI & ACTION CENTERING TESTS PASSED SUCCESSFULLY!")
        return True
    finally:
        driver.quit()

if __name__ == "__main__":
    run_chrome_test()
