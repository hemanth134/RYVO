import os
import pymysql
from dotenv import load_dotenv

load_dotenv()

try:
    connection = pymysql.connect(
        host=os.getenv("DB_HOST"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
        port=int(os.getenv("DB_PORT", 3306))
    )

    print("MySQL Connected Successfully!")

    cursor = connection.cursor()

    cursor.execute("SHOW TABLES")

    print("\nAvailable Tables:")

    for table in cursor.fetchall():
        print(table[0])

    cursor.close()
    connection.close()

except Exception as e:
    print("Connection Failed:", e)