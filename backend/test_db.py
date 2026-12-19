import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy import URL

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), ".env"), override=True)

print("DB password loaded:", bool(os.getenv("DB_PASSWORD")))

db_password = os.getenv("DB_PASSWORD")

print("Password loaded:", bool(db_password))
print("Password length:", len(db_password or ""))

url = URL.create(
    drivername="mysql+pymysql",
    username=os.getenv("DB_USER"),
    password=db_password,
    host=os.getenv("DB_HOST"),
    port=int(os.getenv("DB_PORT")),
    database=os.getenv("DB_NAME")
)

print("URL password exists:", url.password is not None)
print("URL password length:", len(url.password or ""))

engine = create_engine(url)

try:
    with engine.connect() as connection:
        print("MySQL Connected Successfully!")

        result = connection.execute(text("SHOW TABLES"))

        print("\nAvailable Tables:")

        for table in result:
            print(table[0])

except Exception as e:
    print("Database Connection Failed:", e)