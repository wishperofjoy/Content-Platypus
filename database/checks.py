import os
from typing import Dict, List
from pymongo.results import InsertOneResult
from dotenv import load_dotenv
from fastapi import HTTPException, status
from database.db import database

# Load environment variables from a .env file
load_dotenv()

# --- Database Configuration ---

__COLLECTION_NAME__ = "checks"
checks_collection = database[__COLLECTION_NAME__]

# --- Database Connection ---
# It's good practice to create the client once and reuse it.

def _remap_id(document: Dict) -> Dict:
    """Converts a document's '_id' (ObjectId) to a string 'id'."""
    if '_id' in document:
        document['check_id'] = str(document.pop('_id'))
    return document

def add_check_to_db(check_data: Dict) -> str:
    """
    Adds the output of generate_checks into the database.

    Args:
        check_data: A dictionary containing 'name', 'description', and 'system_prompt'.

    Returns:
        The string ID of the newly created workflow.
    
    Raises:
        HTTPException: If the database is not connected or if the insert fails.
    """
    try:
        result: InsertOneResult = checks_collection.insert_one(check_data)
        if not result.acknowledged:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to insert workflow into the database."
            )
        return str(result.inserted_id)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An unexpected error occurred: {e}"
        )


def list_checks() -> List[Dict]:
    """
    Gets the list of all the title, description, system_prompt for the checks .
    
    Returns:
        A list of dictionaries for each checks, ordered by most recently created.

    Raises:
        HTTPException: If the database is not connected or a query error occurs.
    """
        
    try:
        cursor = checks_collection.find({})
        return [_remap_id(doc) for doc in cursor]
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An unexpected error occurred: {e}"
        )
