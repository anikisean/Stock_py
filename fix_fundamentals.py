import pandas as pd
import numpy as np
from FinMind.data import DataLoader
from sqlalchemy import create_engine, text
from sqlalchemy.types import Date

# 1. 資料庫連線設定
db_url = 'postgresql://postgres:Passw0rd@localhost:5432/postgres'
engine = create_engine(db_url)
dl = DataLoader()

def upsert_data(df, table_name, constraint_cols):
    if df.empty: return
    # 確保寫入前日期格式正確
    df['announcement_date'] = pd.to_datetime(df['announcement_date']).dt.date
    
    with engine.begin() as conn:
        dtype_map = {'announcement_date': Date}
        df.to_sql('temp_import', conn, if_exists='replace', index=False, dtype=dtype_map)
        
        cols = ", ".join([f'"{c}"' for c in df.columns])
        select_cols = ", ".join([f'CAST("{c}" AS DATE)' if c == 'announcement_date' else f'"{c}"' for c in df.columns])
        update_cols = ", ".join([f'"{c}" = EXCLUDED."{c}"' for c in df.columns if c not in constraint_cols])
        conflict_target = ", ".join([f'"{c}"' for c in constraint_cols])
        
        sql = f"""
        INSERT INTO {table_name} ({cols})
        SELECT {select_cols} FROM temp_import
        ON CONFLICT ({conflict_target}) 
        DO UPDATE SET {update_cols};
        """
        conn.execute(text(sql))
        conn.execute(text("DROP TABLE temp_import"))

def sync_full_fundamentals(stock_id):
    print(f"🚀 正在補齊 {stock_id} 的全方位基本面數據與公告日...")
    df = dl.taiwan_stock_financial_statement(stock_id=stock_id, start_date='2016-01-01')
    
    if df.empty: return

    # 映射 FinMind 標籤到您的資料庫欄位
    target_tags = {
        'EPSTaxAfter': 'eps',
        'GrossProfitMargin': 'gross_margin',
        'ReturnOnEquityTaxAfter': 'roe',
        'NetValuePerShare': 'book_value'
    }

    # 1. 篩選與轉置
    df_filtered = df[df['type'].isin(target_tags.keys())].copy()
    # 使用 pivot_table 並確保索引不重複
    pivot_df = df_filtered.pivot_table(index=['stock_id', 'date'], columns='type', values='value', aggfunc='first').reset_index()
    pivot_df = pivot_df.rename(columns=target_tags)

    # 2. 處理季度與年份
    pivot_df['date_dt'] = pd.to_datetime(pivot_df['date'])
    pivot_df['year'] = pivot_df['date_dt'].dt.year
    pivot_df['month'] = pivot_df['date_dt'].dt.month
    
    def calculate_deadline(row):
        try:
            m = row['month']
            y = int(row['year'])
            if m <= 4: q, ty, d = 4, y - 1, '03-31'
            elif m <= 6: q, ty, d = 1, y, '05-15'
            elif m <= 9: q, ty, d = 2, y, '08-14'
            else: q, ty, d = 3, y, '11-14'
            # 回傳一組明確的數值
            return pd.Series([q, f"{ty + (1 if q==4 else 0)}-{d}"])
        except:
            return pd.Series([None, None])

    # 一次性計算季度與公告日，避免 ValueError
    pivot_df[['quarter', 'announcement_date']] = pivot_df.apply(calculate_deadline, axis=1)
    
    # 3. 清洗與 Upsert
    # 確保數值欄位為 float 並處理 NaN
    num_cols = ['eps', 'gross_margin', 'roe', 'book_value']
    for col in num_cols:
        if col in pivot_df.columns:
            pivot_df[col] = pd.to_numeric(pivot_df[col], errors='coerce').fillna(0)
        else:
            pivot_df[col] = 0

    final_df = pivot_df[['stock_id', 'year', 'quarter', 'eps', 'gross_margin', 'roe', 'book_value', 'announcement_date']].dropna(subset=['year', 'quarter'])
    
    upsert_data(final_df, 'quarterly_financials', ['stock_id', 'year', 'quarter'])
    print(f"✅ {stock_id} 同步完成，已填補 ROE/毛利率/公告日。")

if __name__ == "__main__":
    # 針對您剛才查不到 EPS 的重點股票進行修復
    stocks_to_fix = ['5529', '2548', '4157', '1101', '2330']
    for sid in stocks_to_fix:
        try:
            sync_full_fundamentals(sid)
        except Exception as e:
            print(f"❌ {sid} 修復失敗: {e}")
