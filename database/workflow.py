import os
from typing import Dict, List, Optional
from pymongo import MongoClient
from pymongo.results import InsertOneResult
from bson import ObjectId
from bson.errors import InvalidId
from dotenv import load_dotenv
from fastapi import HTTPException, status
from database.db import database

# Load environment variables from a .env file
load_dotenv()

# --- Database Configuration ---

__COLLECTION_NAME__ = "workflows"
workflows_collection = database[__COLLECTION_NAME__]

# --- Database Connection ---
# It's good practice to create the client once and reuse it.

def _remap_id(document: Dict) -> Dict:
    """Converts a document's '_id' (ObjectId) to a string 'id'."""
    if '_id' in document:
        document['workflow_id'] = str(document.pop('_id'))
    return document

def add_workflow_to_db(workflow_data: Dict) -> str:
    """
    Adds the output of generate_workflow_from_action into the database.

    Args:
        workflow_data: A dictionary containing 'name', 'description', and 'system_prompt'.

    Returns:
        The string ID of the newly created workflow.
    
    Raises:
        HTTPException: If the database is not connected or if the insert fails.
    """
    try:
        result: InsertOneResult = workflows_collection.insert_one(workflow_data)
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


def list_workflows() -> List[Dict]:
    """
    Gets the list of all the title, description, and id of the workflows.
    
    Returns:
        A list of dictionaries for each workflow, ordered by most recently created.

    Raises:
        HTTPException: If the database is not connected or a query error occurs.
    """
 
    try:
        projection = {"name": 1, "description": 1}
        cursor = workflows_collection.find({}, projection).sort("_id", -1)
        return [_remap_id(doc) for doc in cursor]
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An unexpected error occurred: {e}"
        )

def get_workflow_by_id(workflow_id: str) -> Dict:
    """
    Gets the entire database object for a given workflow ID.

    Args:
        workflow_id: The string ID of the workflow to retrieve.

    Returns:
        A dictionary containing all data for the requested workflow.
    
    Raises:
        HTTPException: If the ID is invalid, the workflow is not found,
                       or a database error occurs.
    """

    try:
        obj_id = ObjectId(workflow_id)
        document = workflows_collection.find_one({"_id": obj_id})
        
        if document:
            return _remap_id(document)
        
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow with ID '{workflow_id}' not found."
        )
    except InvalidId:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"The provided ID '{workflow_id}' is not a valid ObjectId."
        )
    except HTTPException as e:
        # Re-raise the 404 HTTPException
        raise e
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An unexpected error occurred: {e}"
        )

