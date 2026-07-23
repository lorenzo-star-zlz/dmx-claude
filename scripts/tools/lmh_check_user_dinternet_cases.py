#!/usr/bin/python3
import os

from pymongo import MongoClient
from pymongo.errors import ConnectionFailure
from datetime import datetime, timedelta

host = "58.211.36.28"
port = 27017

def check_mongo_db_status(host, port):
    password = os.environ.get("DMX_MONGO_PASSWORD")
    if not password:
        raise RuntimeError("DMX_MONGO_PASSWORD is required")
    try:
        client = MongoClient(
            host, port, serverSelectionTimeoutMS=10000,
            username='admin',
            password=password,
            authSource='admin',
        )
        client.admin.command('ping')

        return client
    except ConnectionFailure:
        print("Cannot connect to MongoDB service, please check if the service is running")


mongo_client = check_mongo_db_status(host, port)


def filter_cases(user, start_time, end_time):
    if user not in mongo_client.list_database_names():
        print(f"User '{user}' not found in MongoDB")
        return []
    else:
        db = mongo_client[user]

    cases = []

    # Get all collections in the database
    collections = db.list_collection_names()
    print(f"Found {len(collections)} collections in database '{user}'")

    for collection_name in collections:
        collection = db[collection_name]
        info_json = collection.find_one({'file_name': 'info.json'})
        case_name = info_json.get('case_name') if info_json else collection_name
        if info_json:
            if 'upload_time_utc' not in info_json:
                continue
            else:
                upload_time = (info_json['upload_time_utc'] + timedelta(hours=8)).replace(tzinfo=None)
                if start_time <= upload_time <= end_time:
                    cases.append(case_name)
                    # print(f"Case '{case_name}' uploaded at {upload_time}")

    print(f"Total cases found for user {user} during time {start_time} - {end_time}: {len(cases)}")
    return cases


if __name__ == "__main__":
    """
    usage: python cases_filter_by_time.py

    This script will filter cases uploaded by user between start_time and end_time

    params:
    - user: str, user name
    - start_time: datetime, start time
    - end_time: datetime, end time
    """

    filter_cases('lmh', datetime(2025, 3, 1), datetime(2025, 3, 31))
    filter_cases('wyh', datetime(2025, 3, 1), datetime(2025, 3, 31))
    filter_cases('gxa', datetime(2025, 3, 1), datetime(2025, 3, 31))
    filter_cases('lyx', datetime(2025, 3, 1), datetime(2025, 3, 31))
    filter_cases('cc', datetime(2025, 3, 1), datetime(2025, 3, 31))
    filter_cases('czl', datetime(2025, 3, 1), datetime(2025, 3, 31))
