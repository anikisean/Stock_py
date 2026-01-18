import pandas as pd
from sqlalchemy import create_engine, text
from datetime import datetime

# ==========================================
# 資料庫連線
# ==========================================
DB_URL = 'postgresql+psycopg2://postgres:Passw0rd@127.0.0.1:5432/postgres'
engine = create_engine(DB_URL)

def create_aggregated_theme_table_safe():
    print(f"🚀 [{datetime.now()}] 啟動題材扁平化 (安全更新模式)...")
    
    try:
        with engine.begin() as conn:
            # 1. 確保資料表結構存在 (如果第一次執行，還是要建表)
            # 使用 IF NOT EXISTS 避免報錯
            create_table_sql = """
            CREATE TABLE IF NOT EXISTS stock_themes_combined (
                stock_id VARCHAR(10) PRIMARY KEY,
                all_themes TEXT,
                updated_at DATE
            );
            """
            conn.execute(text(create_table_sql))

            # 2. 清空資料表 (TRUNCATE) 
            # 這比 DELETE 快，而且不會破壞依賴這張表的 View
            print("   🧹 清空舊資料 (保留表格結構)...")
            conn.execute(text("TRUNCATE TABLE stock_themes_combined;"))

            # 3. 插入最新彙整資料
            print("   📥 寫入新資料...")
            insert_sql = """
            INSERT INTO stock_themes_combined (stock_id, all_themes, updated_at)
            SELECT 
                stock_id, 
                STRING_AGG(theme_name, '、' ORDER BY theme_name) AS all_themes,
                CURRENT_DATE
            FROM stock_themes
            GROUP BY stock_id;
            """
            conn.execute(text(insert_sql))
            
        print("✅ 成功更新！")
        print("   您的視圖 'v_master_analysis_final' 現在應該已經自動抓到最新題材了！")
        
    except Exception as e:
        print(f"❌ 更新失敗: {e}")

if __name__ == "__main__":
    create_aggregated_theme_table_safe()
