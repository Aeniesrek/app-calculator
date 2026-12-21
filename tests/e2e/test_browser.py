"""E2E テスト（Selenium・ヘッドレス Chrome）。デプロイワークフローの手順4で実行する。

  BASE_URL=http://xxxx.ap-northeast-1.elb.amazonaws.com pytest tests/e2e

ブラウザ → ALB → ECS タスク → DynamoDB の経路全体を確認する。
本番のデータストアに計算履歴を書き込む（TTL 30日で削除される）。
"""

import os
import uuid

import pytest
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

BASE_URL = os.getenv("BASE_URL")

# BASE_URL が設定されていなければ、このファイルのテストを全部スキップする。
pytestmark = pytest.mark.skipif(not BASE_URL, reason="BASE_URL が未設定")


# ヘッドレス Chrome を起動し、テスト終了後に終了する。
@pytest.fixture
def driver():
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")  # 画面を出さずに動かす（GitHub Actions には画面がないため）
    options.add_argument("--no-sandbox")  # コンテナ環境では Chrome のサンドボックスが使えないため無効化する
    options.add_argument("--window-size=1280,900")
    # 証明書なし(HTTP)のALBでも開けるよう、ChromeのHTTPS優先モードを無効化する。
    # 有効だとHTTPサイトの前に警告画面が挟まり、titleが空・要素が見つからない状態になる。
    # 独自ドメイン＋ACM証明書でHTTPS化したら不要。
    options.add_argument(
        "--disable-features=HttpsUpgrades,HttpsFirstBalancedModeAutoEnable,HttpsFirstModeV2ForEngagedSites"
    )
    d = webdriver.Chrome(options=options)
    # 待ち方は WebDriverWait（明示的な待ち）に統一する。
    # implicitly_wait（暗黙の待ち）と混ぜると、待ち時間が読めなくなるため Selenium 公式でも非推奨。
    yield d
    d.quit()


# 文字列の1文字ずつ、対応する電卓ボタン（data-key="1" など）をクリックする補助関数。
def click_keys(driver, keys: str):
    for k in keys:
        driver.find_element(By.CSS_SELECTOR, f'[data-key="{k}"]').click()


# ページが開けて、タイトルが正しいこと。
def test_page_loads(driver):
    driver.get(BASE_URL)
    assert "AWS Calculator" in driver.title


# ボタンで 12+30 と押して = を押すと、表示が 42 になること。
# WebDriverWait ＝ 条件を満たすまで最大10秒待つ（サーバーの返事を待つため）。
def test_calculate_with_buttons(driver):
    driver.get(BASE_URL)
    click_keys(driver, "12+30")
    driver.find_element(By.ID, "btn-equals").click()
    WebDriverWait(driver, 10).until(EC.text_to_be_present_in_element_value((By.ID, "display"), "42"))


def test_history_is_recorded(driver):
    """入力した式がDBに記録され、履歴に表示されること。"""
    driver.get(BASE_URL)
    # 他のテスト実行と区別できるユニークな式にする
    # （100000〜999999 のランダムな数 + 1。前回のテストの履歴と見分けるため）
    n = int(uuid.uuid4().int % 900000) + 100000
    expression = f"{n}+1"
    display = driver.find_element(By.ID, "display")
    display.send_keys(expression)  # キーボードで入力
    driver.find_element(By.ID, "btn-equals").click()
    WebDriverWait(driver, 10).until(EC.text_to_be_present_in_element((By.ID, "history"), f"{expression} = {n + 1}"))


# 1/0 を計算すると、エラー欄に「0で割る」と表示されること。
def test_error_message(driver):
    driver.get(BASE_URL)
    driver.find_element(By.ID, "display").send_keys("1/0")
    driver.find_element(By.ID, "btn-equals").click()
    WebDriverWait(driver, 10).until(EC.text_to_be_present_in_element((By.ID, "error"), "0で割る"))
