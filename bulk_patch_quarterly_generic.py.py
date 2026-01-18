import pandas as pd
import numpy as np
from sqlalchemy import create_engine, text
from datetime import datetime
import os

# ==========================================
# 1. 資料庫連線
# ==========================================
DB_URL = 'postgresql+psycopg2://postgres:Passw0rd@127.0.0.1:5432/postgres'
engine = create_engine(DB_URL)

def clean_eps(val):
    """ 處理括號負號、逗號與空值 """
    if pd.isna(val): return 0
    val = str(val).strip().replace(',', '')
    if val in ['', '-', '---', '不適用']: return 0
    # 處理 MOPS 特有的括號負號格式 (1.28) -> -1.28
    if val.startswith('(') and val.endswith(')'):
        val = '-' + val[1:-1]
    try:
        return float(val)
    except:
        return 0

def patch_quarterly_data(filename, year, quarter):
    """ 支援編碼自動切換與參數化匯入 """
    if not os.path.exists(filename):
        print(f"❌ 找不到檔案: {filename}")
        return

    print(f"🚀 [{datetime.now()}] 啟動 {year} Q{quarter} 數據匯入: {filename}")
    
    # 自動計算法定公告日
    if quarter == 4:
        ann_date = f"{year + 1}-03-31"
    else:
        deadline_map = {1: '05-15', 2: '08-14', 3: '11-14'}
        ann_date = f"{year}-{deadline_map[quarter]}"

    # --- 強化編碼讀取邏輯 ---
    df_all = None
    for enc in ['utf-8-sig', 'cp950', 'big5']:
        try:
            df_all = pd.read_csv(filename, encoding=enc, dtype=str, header=None)
            print(f"   💡 成功使用 {enc} 編碼讀取檔案。")
            break
        except UnicodeDecodeError:
            continue
    
    if df_all is None:
        print(f"❌ 無法解析檔案編碼，請確認檔案格式。")
        return

    try:
        # 尋找數據起始行 (以 1101 台泥為標竿)
        start_idx = next((i for i, row in df_all.iterrows() if str(row[0]).strip() == '1101'), -1)
        
        if start_idx == -1:
            print("❌ 找不到數據起始標竿 (1101)，請檢查 CSV 內容。")
            return

        df_data = df_all.iloc[start_idx:]
        updates = []

        for _, row in df_data.iterrows():
            sid = str(row[0]).strip()
            # 僅處理 4 碼純數字代號
            if len(sid) == 4 and sid.isdigit():
                # 根據您的檔案結構，EPS 位於第 13 欄
                eps_val = clean_eps(row[13])
                
                updates.append({
                    'stock_id': sid, 'year': year, 'quarter': quarter,
                    'eps': eps_val, 'announcement_date': ann_date,
                    'roe': 0, 'gross_margin': 0, 'book_value': 0
                })

        if updates:
            with engine.begin() as conn:
                # 使用 UPSERT 邏輯，重複執行會自動更新數值
                stmt = text("""
                    INSERT INTO quarterly_financials (stock_id, year, quarter, eps, announcement_date, roe, gross_margin, book_value)
                    VALUES (:stock_id, :year, :quarter, :eps, :announcement_date, :roe, :gross_margin, :book_value)
                    ON CONFLICT (stock_id, year, quarter) 
                    DO UPDATE SET 
                        eps = EXCLUDED.eps, 
                        announcement_date = EXCLUDED.announcement_date;
                """)
                conn.execute(stmt, updates)
            print(f"✅ Q{quarter} 匯入成功！共處理 {len(updates)} 檔。")

    except Exception as e:
        print(f"❌ 執行失敗: {e}")

# ==========================================
# 3. 批次執行區
# ==========================================
if __name__ == "__main__":
    # 您可以依序放入下載好的檔案名稱
    patch_quarterly_data('2025Q1.csv', 2025, 1)
    # patch_quarterly_data('2025Q2.XLS - 2025Q2.csv', 2025, 2)
    # patch_quarterly_data('2025Q3.csv', 2025, 3)
