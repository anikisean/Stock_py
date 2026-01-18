import pandas as pd
import numpy as np
from FinMind.data import DataLoader
from sqlalchemy import create_engine, text
from sqlalchemy.types import Date
import time

# 1. 資料庫連線設定
db_url = 'postgresql://postgres:Passw0rd@localhost:5432/postgres'
engine = create_engine(db_url)
dl = DataLoader()

def upsert_data(df, table_name, constraint_cols):
    if df.empty: return
    if 'announcement_date' in df.columns:
        df['announcement_date'] = pd.to_datetime(df['announcement_date']).dt.date

    with engine.begin() as conn:
        dtype_map = {'announcement_date': Date} if 'announcement_date' in df.columns else {}
        df.to_sql('temp_import', conn, if_exists='replace', index=False, dtype=dtype_map)
        
        cols = ", ".join([f'"{c}"' for c in df.columns])
        select_cols = ", ".join([f'CAST("{c}" AS DATE)' if c == 'announcement_date' else f'"{c}"' for c in df.columns])
        update_cols = ", ".join([f'"{c}" = EXCLUDED."{c}"' for c in df.columns if c not in constraint_cols])
        conflict_target = ", ".join([f'"{c}"' for c in constraint_cols])
        
        sql = f"""
        INSERT INTO {table_name} ({cols})
        SELECT {select_cols} FROM temp_import
        ON CONFLICT ({conflict_target}) DO UPDATE SET {update_cols};
        """
        conn.execute(text(sql))
        conn.execute(text("DROP TABLE temp_import"))

def sync_stock_data(stock_id):
    """同步單一股票所有數據，加入無限值與空值保護"""
    # --- 1. 營收同步 ---
    rev_df = dl.taiwan_stock_month_revenue(stock_id=stock_id, start_date='2015-01-01')
    if not rev_df.empty:
        rev_df = rev_df.sort_values('date')
        
        # 計算成長率並處理 inf / nan (關鍵修正)
        rev_df['mom_pct'] = rev_df['revenue'].pct_change(periods=1) * 100
        rev_df['yoy_pct'] = rev_df['revenue'].pct_change(periods=12) * 100
        
        # 將 inf 與 -inf 替換為 0，避免資料庫報錯
        rev_df = rev_df.replace([np.inf, -np.inf], 0).fillna(0)
        
        rev_df = rev_df[rev_df['revenue_year'] >= 2016].copy()
        df_rev_clean = pd.DataFrame({
            'stock_id': rev_df['stock_id'],
            'revenue_year': rev_df['revenue_year'],
            'revenue_month': rev_df['revenue_month'],
            'mom_pct': rev_df['mom_pct'],
            'yoy_pct': rev_df['yoy_pct']
        })
        upsert_data(df_rev_clean, 'monthly_revenue', ['stock_id', 'revenue_year', 'revenue_month'])

    # --- 2. 財報 (EPS) 同步 ---
    eps_raw = dl.taiwan_stock_financial_statement(stock_id=stock_id, start_date='2016-01-01')
    eps_tags = ['EPSTaxAfter', 'EPS', '每股盈餘', '每股盈餘(元)']
    eps_df = eps_raw[eps_raw['type'].isin(eps_tags)].copy()
    if not eps_df.empty:
        eps_df['date_dt'] = pd.to_datetime(eps_df['date'])
        eps_df['year'] = eps_df['date_dt'].dt.year
        eps_df['month'] = eps_df['date_dt'].dt.month
        
        def map_q(m):
            if m <= 4: return 4
            if m <= 6: return 1
            if m <= 9: return 2
            return 3
        eps_df['quarter'] = eps_df['month'].apply(map_q)
        eps_df.loc[eps_df['quarter'] == 4, 'year'] = eps_df['year'] - 1
        
        def get_deadline(row):
            y, q = int(row['year']), int(row['quarter'])
            ty = y + 1 if q == 4 else y
            d_map = {1: '05-15', 2: '08-14', 3: '11-14', 4: '03-31'}
            return f"{ty}-{d_map[q]}"
            
        df_eps_clean = pd.DataFrame({
            'stock_id': eps_df['stock_id'], 'year': eps_df['year'], 'quarter': eps_df['quarter'],
            'eps': eps_df['value'], 'announcement_date': eps_df.apply(get_deadline, axis=1)
        })
        upsert_data(df_eps_clean, 'quarterly_financials', ['stock_id', 'year', 'quarter'])

if __name__ == "__main__":
    print("📋 正在檢查股票清單並啟動同步...")
    try:
        stock_list_df = pd.read_sql("SELECT stock_id, stock_name FROM stock_info", engine)
    except:
        stock_list_df = dl.taiwan_stock_info()
        stock_list_df.to_sql('stock_info', engine, if_exists='replace', index=False)

    stocks = stock_list_df.to_dict('records')
    total = len(stocks)
    
    for i, stock in enumerate(stocks, 1):
        sid = stock['stock_id']
        if not sid.isdigit() or len(sid) > 4: continue
            
        try:
            print(f"[{i}/{total}] 正在處理 {sid}...")
            sync_stock_data(sid)
            time.sleep(0.3) 
        except Exception as e:
            print(f"❌ {sid} 失敗: {e}")
            continue

    print("\n🏁 全市場補完任務完成！現在您可以放心休息了。")
