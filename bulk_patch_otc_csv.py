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

def clean_num(val):
    """ 處理括號負號、逗號與特殊空值 """
    if pd.isna(val): return 0
    val = str(val).strip().replace(',', '')
    if val in ['', '-', '---', '不適用', 'NaN']: return 0
    # 處理報表常見的括號負號 (0.73) -> -0.73
    if val.startswith('(') and val.endswith(')'):
        val = '-' + val[1:-1]
    try: return float(val)
    except: return 0

def patch_otc_plus_bookvalue(filename, year, quarter):
    """ 專為櫃買中心(OTC) CSV 設計，修正日期格式並加入淨值 """
    if not os.path.exists(filename):
        print(f"❌ 找不到檔案: {filename}")
        return

    print(f"🚀 [{datetime.now()}] 處理上櫃數據 (EPS+淨值): {filename}")
    
    # --- 關鍵修正：計算法定公告日 (確保包含年份 YYYY-MM-DD) ---
    if quarter == 4:
        ann_date = f"{year + 1}-03-31"
    else:
        # 修正原本只給 MM-DD 的錯誤
        deadline_map = {1: '05-15', 2: '08-14', 3: '11-14'}
        ann_date = f"{year}-{deadline_map[quarter]}"

    # --- 讀取邏輯 ---
    df_all = None
    for enc in ['utf-8-sig', 'cp950', 'big5']:
        try:
            df_all = pd.read_csv(filename, encoding=enc, dtype=str, header=None)
            break
        except: continue
    
    if df_all is None: return

    # 尋找數據起始點 (偵測 4 碼數字)
    start_idx = -1
    for i, row in df_all.iterrows():
        sid = str(row[0]).strip()
        if len(sid) == 4 and sid.isdigit():
            start_idx = i
            break
    
    if start_idx == -1: return

    df_data = df_all.iloc[start_idx:]
    updates = []

    for _, row in df_data.iterrows():
        sid = str(row[0]).strip()
        if len(sid) == 4 and sid.isdigit():
            # 欄位對應: 13 是 EPS, 15 是 每股淨值
            eps_val = clean_num(row[13])
            bv_val = clean_num(row[15])
            
            updates.append({
                'stock_id': sid, 'year': year, 'quarter': quarter,
                'eps': eps_val, 
                'book_value': bv_val, 
                'announcement_date': ann_date
            })

    if updates:
        with engine.begin() as conn:
            stmt = text("""
                INSERT INTO quarterly_financials (stock_id, year, quarter, eps, book_value, announcement_date, roe, gross_margin)
                VALUES (:stock_id, :year, :quarter, :eps, :book_value, :announcement_date, 0, 0)
                ON CONFLICT (stock_id, year, quarter) 
                DO UPDATE SET 
                    eps = EXCLUDED.eps, 
                    book_value = EXCLUDED.book_value,
                    announcement_date = EXCLUDED.announcement_date;
            """)
            conn.execute(stmt, updates)
        print(f"✅ 成功補齊 {len(updates)} 筆 Q{quarter} 資料。")

if __name__ == "__main__":
    # 批次處理所有上櫃檔案
    files = [
        ('O_2025Q3_國內上櫃.csv', 3), ('O_2025Q3_國外上櫃.csv', 3),
        ('O_2025Q2_國內上櫃.csv', 2), ('O_2025Q2_國外上櫃.csv', 2),
        ('O_2025Q1_國內上櫃.csv', 1), ('O_2025Q1_國外上櫃.csv', 1)
    ]
    for f, q in files:
        patch_otc_plus_bookvalue(f, 2025, q)
