from database.db import database
from database.schema import NotesVersion
from fastapi import HTTPException
from fastapi import HTTPException, status
from pymongo.results import InsertOneResult
from bson import ObjectId

__COLLECTION_NAME__ = "note_versions"

note_versions_collection  =  database[__COLLECTION_NAME__]

def create_initial_version(note_id : str):
    note_version = NotesVersion(note_id=note_id)
    note_version_dict = note_version.model_dump()
    result: InsertOneResult = note_versions_collection.insert_one(note_version_dict)
    if not result.acknowledged:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to insert note version into the database."
        )
        
    created_note_version = note_versions_collection.find_one({"_id": result.inserted_id})
    created_note_version["note_version_id"] = str(created_note_version["_id"])
    del created_note_version["_id"]

    return created_note_version
        