from database.db import database
from database.schema import NoteCreate
from fastapi import HTTPException
from fastapi import HTTPException, status
from pymongo.results import InsertOneResult
from bson import ObjectId
from database.audio_db import create_audio_document

__COLLECTION_NAME__ = "notes"

notes_collection  =  database[__COLLECTION_NAME__]

def add_new_note():
    
    try:
        note = NoteCreate()
        note_dict = note.model_dump()
        
        # 2. Insert the dictionary into the database
        result: InsertOneResult = notes_collection.insert_one(note_dict)

        # 3. Check if the insert was acknowledged
        if not result.acknowledged:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to insert note into the database."
            )

        # 4. Fetch the newly created document using the inserted_id
        created_note =  notes_collection.find_one({"_id": result.inserted_id})

        # 5. If the note is found, return it (it will be automatically serialized to JSON)
        if created_note:
            # Pydantic v2 can handle the ObjectId conversion automatically in the response_model
            return created_note
        
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Note with id {result.inserted_id} not found after creation."
        )

    except Exception as ex:
        # It's better to log the original exception and return a clean error message
        print(f"An error occurred: {ex}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred on the server."
        )
    
def get_all_notes_from_db():
    """
    Retrieves all notes and populates the 'audio' field efficiently using
    a single MongoDB aggregation query with $lookup.
    """
    pipeline = [
        {
            "$lookup": {
                "from": "audio",              # The collection to join with
                "localField": "audio_id",     # The field from the 'notes' collection
                "foreignField": "_id",        # The field from the 'audio' collection
                "as": "audio_object"          # The name for the new array field
            }
        },
        {
            "$addFields": {
                # Create a new field 'audio' from the 'audio_object' array.
                # If the array is not empty, take the first element.
                # If it's empty (no match found), the field will be null.
                "audio": { "$arrayElemAt": ["$audio_object", 0] }
            }
        },
        {
            "$project": {
                # Remove the temporary 'audio_object' array and the original 'audio_id'
                # to match the Pydantic response model.
                "audio_object": 0,
                "audio_id": 0 
            }
        }
    ]
    
    # .aggregate() returns a cursor, so we convert it to a list
    populated_notes = list(notes_collection.aggregate(pipeline))
    return populated_notes

async def add_audio_to_note_in_db(note_id: str, audio_file) -> dict:
    """
    Creates an audio document, links its ID to a note, and returns the new audio ID.
    """
    try:
        # 1. Create the audio document using your existing function.
        # This assumes `create_audio_document` returns a dictionary of the created document.
        new_audio_doc = await create_audio_document(audio_file)
        print(new_audio_doc)
        audio_id = new_audio_doc.inserted_id

        # 2. Validate the provided note_id to prevent errors.
        if not ObjectId.is_valid(note_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"The provided note ID '{note_id}' is not a valid ObjectId."
            )

        # 3. Find the note by its ID and update it by setting the audio_id field.
        result = notes_collection.update_one(
            {"_id": ObjectId(note_id)},
            {"$set": {"audio_id": audio_id}}
        )

        # 4. Check if any document was actually found and updated.
        if result.matched_count == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Note with ID '{note_id}' not found."
            )

        # 5. Return the ID of the new audio document as a string.
        return {"audio_id": str(audio_id)}

    except HTTPException as e:
        # Re-raise HTTPExceptions so FastAPI can handle them
        raise e
    except Exception as e:
        # Catch any other unexpected errors
        print(f"An unexpected error occurred: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while adding audio to the note."
        )
    
def find_note(note_id : str):
    existing_note = notes_collection.find_one({"_id":note_id})
    return existing_note

def update_note(note_id : str, update_dict : dict):
    result  = notes_collection.update_one(
        {"_id":note_id},
        {"$set":update_dict}
    )

    return result