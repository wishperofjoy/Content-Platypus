import os
from pymongo import MongoClient
from dotenv import load_dotenv
import certifi

__DATABASE_NAME__ = "content_playpus"

load_dotenv()

database_connection_string = os.getenv("MONGO_CONNECTION_STRING")

print(database_connection_string)

try:
    db_client = MongoClient(database_connection_string, tlsCAFile=certifi.where())
    database = db_client[__DATABASE_NAME__]

    db_client.server_info()

    print("Connecting to MongoDB is successful.")
except Exception as e:
    print(f"Error in connecting to db {e}")