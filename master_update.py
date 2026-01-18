import time
import logging
from datetime import datetime
from sqlalchemy import create_engine

# 導入模組
import update_market_sentiment as sentiment
import daily_update_v2 as price
import daily_update_chips_bulk_v8 as chips_twse
import daily_update_chips_otc_v5 as chips_otc
import fix_fundamentals2 as fundamentals

# 設定日誌記錄 (強制 UTF-8 並移除 Emoji 防止 CP950 錯誤)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    handlers=[
        logging.FileHandler("update_log.txt", encoding='utf-8'),
        logging.StreamHandler()
    ]
)

def run_task(task_name, func, *args):
    logging.info(f"START: {task_name}")
    start_time = time.time()
    try:
        func(*args)
        duration = time.time() - start_time
        logging.info(f"FINISH: {task_name} (Duration: {duration:.2f}s)")
    except Exception as e:
        logging.error(f"ERROR: {task_name} | {str(e)}")

def main():
    print(f"==================================================")
    print(f"🚀 [{datetime.now()}] 啟動全自動台股數據更新系統")
    print(f"==================================================")

    # 依序執行任務
    run_task("Market Sentiment Index", sentiment.update_market_index)
    run_task("Daily Stock Prices", price.main)
    run_task("TWSE Chips Data", chips_twse.main)
    run_task("OTC Chips Data", chips_otc.main)
    run_task("Financial Fundamentals", fundamentals.main)

    print(f"==================================================")
    print(f"🏁 [{datetime.now()}] 任務執行完畢，請檢查 update_log.txt。")
    print(f"==================================================")

if __name__ == "__main__":
    main()
