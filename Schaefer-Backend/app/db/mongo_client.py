from pymongo import MongoClient
from datetime import datetime

def insert_by_label(uri, db_name, colname, payload):
    client = MongoClient(uri)
    try:
        db   = client[db_name]
        coll = db[colname]

        print(payload)
        doc = { sec['label']: sec['features'] for sec in payload }
        doc['sections'] = list(doc.keys())
        result = coll.insert_one(doc)
        print(f"inserted_id = {result.inserted_id}")
    finally:
        client.close()

def store_processed_json(uri: str, db_name: str, colname: str, key: str, processed_json: dict):
    """
    Persist an arbitrary processed JSON payload under a given key.

    Args:
        uri:          MongoDB connection URI.
        db_name:      Name of the database.
        colname:      Name of the collection.
        key:          The document’s key (will be stored as the "_id").
        processed_json:  The JSON-compatible dict to store.
    """
    client = MongoClient(uri)
    try:
        db   = client[db_name]
        coll = db[colname]

        doc = {
            "_id":       key,
            "payload":   processed_json,
            "saved_at":  datetime.utcnow()
        }

        # Upsert: replace if exists, otherwise insert
        result = coll.replace_one(
            {"_id": key},
            doc,
            upsert=True
        )
        if result.upserted_id:
            print(f"Inserted new document with _id={result.upserted_id}")
        else:
            print(f"Replaced existing document with _id={key}")

    finally:
        client.close()

def load_processed_json(uri: str, db_name: str, colname: str, key: str) -> dict:
    """
    Retrieve the JSON payload stored under a given key.

    Args:
        uri:       MongoDB connection URI.
        db_name:   Name of the database.
        colname:   Name of the collection.
        key:       The document’s key (the "_id" you used when storing).

    Returns:
        The raw dict you stored as `processed_json`.

    Raises:
        KeyError: if no document exists with that key.
    """
    client = MongoClient(uri)
    try:
        coll = client[db_name][colname]
        doc = coll.find_one({"_id": key})
        if not doc:
            raise KeyError(f"No document found with _id={key}")
        return doc["payload"]
    finally:
        client.close()