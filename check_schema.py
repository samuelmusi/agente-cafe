import psycopg2

conn = psycopg2.connect(
    host='db.hdxeqnhrascixiijrsxe.supabase.co',
    database='postgres',
    user='postgres',
    password='postgres',
    port=5432
)
cur = conn.cursor()
cur.execute("""
SELECT table_name, column_name, data_type 
FROM information_schema.columns 
WHERE table_schema = 'public' 
AND table_name IN ('lotes_tostado', 'cafe_tostado', 'cafe_verde', 'proveedores', 'categorias_gasto', 'tipos_gasto') 
ORDER BY table_name, ordinal_position;
""")
for row in cur.fetchall():
    print(f'{row[0]}: {row[1]} ({row[2]})')