import pandas as pd
import numpy as np
from FinMind.data import DataLoader
from sqlalchemy import create_engine, text
from sqlalchemy.types import Date
import time

# 1. 資料庫連線
db_url = 'postgresql+psycopg2://postgres:Passw0rd@127.0.0.1:5432/postgres'
engine = create_engine(db_url)
dl = DataLoader()

def check_missing_q3(stock_id):
    """檢查是否缺少 2025 Q3 資料"""
    query = f"SELECT 1 FROM quarterly_financials WHERE stock_id = '{stock_id}' AND year = 2025 AND quarter = 3 LIMIT 1;"
    with engine.connect() as conn:
        result = conn.execute(text(query)).fetchone()
    return result is not None

def upsert_data(df, table_name, constraint_cols):
    if df.empty: return
    df['announcement_date'] = pd.to_datetime(df['announcement_date']).dt.date
    with engine.begin() as conn:
        dtype_map = {'announcement_date': Date}
        df.to_sql('temp_import', conn, if_exists='replace', index=False, dtype=dtype_map)
        cols = ", ".join([f'"{c}"' for c in df.columns])
        select_cols = ", ".join([f'CAST("{c}" AS DATE)' if c == 'announcement_date' else f'"{c}"' for c in df.columns])
        update_cols = ", ".join([f'"{c}" = EXCLUDED."{c}"' for c in df.columns if c not in constraint_cols])
        conflict_target = ", ".join([f'"{c}"' for c in constraint_cols])
        sql = f"INSERT INTO {table_name} ({cols}) SELECT {select_cols} FROM temp_import ON CONFLICT ({conflict_target}) DO UPDATE SET {update_cols};"
        conn.execute(text(sql))
        conn.execute(text("DROP TABLE temp_import"))

def sync_full_fundamentals(stock_id):
    print(f"🚀 正在補齊 {stock_id} 2024-2025 歷史數據...")
    df = dl.taiwan_stock_financial_statement(stock_id=stock_id, start_date='2024-01-01')
    
    if df.empty: 
        print(f"   ⚠️ {stock_id} 無原始財報資料。")
        return

    # 映射標籤
    target_tags = {'EPSTaxAfter': 'eps', 'GrossProfitMargin': 'gross_margin', 
                   'ReturnOnEquityTaxAfter': 'roe', 'NetValuePerShare': 'book_value'}

    # 1. 篩選與轉置
    df_filtered = df[df['type'].isin(target_tags.keys())].copy()
    if df_filtered.empty: return

    pivot_df = df_filtered.pivot_table(index=['stock_id', 'date'], columns='type', values='value', aggfunc='first').reset_index()
    
    # --- 關鍵修正：確保所有預期欄位都存在，缺失的補 0 ---
    pivot_df = pivot_df.reindex(columns=['stock_id', 'date'] + list(target_tags.keys()), fill_value=0)
    pivot_df = pivot_df.rename(columns=target_tags)

    # 2. 處理季度與公告日
    pivot_df['date_dt'] = pd.to_datetime(pivot_df['date'])
    pivot_df['year'] = pivot_df['date_dt'].dt.year
    pivot_df['month'] = pivot_df['date_dt'].dt.month
    
    def calculate_deadline(row):
        try:
            m, y = row['month'], int(row['year'])
            if m <= 4: q, ty, d = 4, y - 1, '03-31'
            elif m <= 6: q, ty, d = 1, y, '05-15'
            elif m <= 9: q, ty, d = 2, y, '08-14'
            else: q, ty, d = 3, y, '11-14'
            return pd.Series([q, f"{ty + (1 if q==4 else 0)}-{d}"])
        except:
            return pd.Series([None, None])

    # 再次確認 pivot_df 不為空才執行 apply
    if not pivot_df.empty:
        new_cols = pivot_df.apply(calculate_deadline, axis=1)
        pivot_df[['quarter', 'announcement_date']] = new_cols
    
    # 3. 清洗與寫入
    final_df = pivot_df[['stock_id', 'year', 'quarter', 'eps', 'gross_margin', 'roe', 'book_value', 'announcement_date']].dropna()
    upsert_data(final_df, 'quarterly_financials', ['stock_id', 'year', 'quarter'])
    print(f"✅ {stock_id} 補齊成功。")

if __name__ == "__main__":
    stock_list_df = pd.read_sql("SELECT stock_id FROM stock_info WHERE length(stock_id) = 4", engine)
    stocks = stock_list_df['stock_id'].tolist()
    
    for i, sid in enumerate(stocks, 1):
        if check_missing_q3(sid):
            continue
        try:
            sync_full_fundamentals(sid)
            time.sleep(0.5) 
        except Exception as e:
            print(f"❌ {sid} 失敗: {e}")
