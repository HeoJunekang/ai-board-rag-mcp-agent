import os

from pymongo import MongoClient

uri = os.environ["MONGODB_URI"]

with MongoClient(uri, serverSelectionTimeoutMS=5000) as client:
    print(client.admin.command("ping"))