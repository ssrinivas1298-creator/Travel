import os
import pymongo
from dotenv import load_dotenv

# Load .env from project root (TravelGuideAI/)
_env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env')
load_dotenv(_env_path, override=True)

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
DB_NAME = "travel_guide_ai"

client = None
db = None

def get_database():
    global client, db
    if db is not None:
        try:
            client.admin.command('ping')
            return db
        except Exception:
            # Connection lost, reset and retry
            db = None
            client = None
    
    try:
        client = pymongo.MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        db = client[DB_NAME]
        # Verify connection
        client.admin.command('ping')
        print("Connected to MongoDB successfully.")
        return db
    except Exception as e:
        print(f"Error connecting to MongoDB: {e}")
        db = None
        client = None
        return None
