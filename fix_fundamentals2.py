import pandas as pd
import numpy as np
from FinMind.data import DataLoader
from sqlalchemy import create_engine, text
import time

# 1. 資料庫連線
db_url = 'postgresql://postgres:Passw0rd@localhost:5432/postgres'
engine = create_engine(db_url)
dl = DataLoader()

def check_exists(stock_id, table):
    """檢查該股票是否已有最新數據，避免浪費 API 配額"""
    query = f"SELECT 1 FROM {table} WHERE stock_id = '{stock_id}' AND year = 2025 AND quarter = 4 LIMIT 1;"
    with engine.connect() as conn:
        result = conn.execute(text(query)).fetchone()
    return result is not None

def sync_with_retry(func, stock_id, retries=3, delay=10):
    """重試邏輯：遇到 'data' 錯誤時自動等待"""
    for i in range(retries):
        try:
            df = func(stock_id=stock_id, start_date='2024-01-01')
            if 'data' in str(df): # 模擬檢查回傳是否異常
                raise KeyError('data')
            return df
        except Exception as e:
            if 'data' in str(e):
                wait = delay * (2 ** i)
                print(f"⚠️ {stock_id} 觸發 API 限制，等待 {wait} 秒後重試...")
                time.sleep(wait)
            else:
                raise e
    return pd.DataFrame()

def sync_enhanced(stock_id):
    # --- 1. 財報同步 (優先回溯至 2024 以補齊歷史) ---
    if check_exists(stock_id, 'quarterly_financials'):
        print(f"⏩ {stock_id} 財報已存在，跳過。")
    else:
        df = sync_with_retry(dl.taiwan_stock_financial_statement, stock_id)
        if not df.empty:
            # ... 此處放入您之前的 Pivot 與公告日計算邏輯 ...
            # 注意：務必補上 2025 Q1-Q3 的資料，View 才會有值
            pass 

    # --- 2. 營收同步 ---
    # 同理，可以檢查資料庫中 2025-12 是否已有資料
    pass

if __name__ == "__main__":
    # 讀取清單，並優先處理「之前失敗」或「代號大於 8000」的股票
    print("📋 正在啟動增量更新程序...")
    stock_list_df = pd.read_sql("SELECT stock_id FROM stock_info WHERE length(stock_id) = 4", engine)
    stocks = stock_list_df['stock_id'].tolist()
    
    for i, sid in enumerate(stocks, 1):
        try:
            print(f"[{i}/{len(stocks)}] 正在核對 {sid}...")
            sync_enhanced(sid)
            time.sleep(0.5) # 穩定的節奏比快重要
        except Exception as e:
            print(f"❌ {sid} 最終失敗: {e}")
