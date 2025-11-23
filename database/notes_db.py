from database.db import database
from database.schema import NoteCreate
from fastapi import HTTPException
from fastapi import HTTPException, status
from pymongo.results import InsertOneResult
from bson import ObjectId
from database.audio_db import create_audio_document
from database.note_versions import create_initial_version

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
        print(created_note)

        # 5. Create the initial version of the note
        note_version = create_initial_version(str(created_note["_id"]))

        notes_collection.update_one({"_id": result.inserted_id}, {"$push": {"versions": note_version}})
        print("Note version added successfully")
        # 6. If the note is found, return it (it will be automatically serialized to JSON)
        created_note = notes_collection.find_one({"_id": result.inserted_id})
        created_note["note_id"] = str(created_note["_id"])
        del created_note["_id"]
        return created_note

    except HTTPException as e:
        # Re-raise HTTPExceptions so FastAPI can handle them
        raise e
    except Exception as e:
        # Catch any other unexpected errors
        print(f"An unexpected error occurred: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while adding note to the database."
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
    populated_notes = list(notes_collection.find())
    for note in populated_notes:
        note['note_id'] = str(note.pop('_id'))
    return populated_notes

async def add_audio_to_note_in_db(note_id: str, audio_file) -> dict:
    """
    Creates an audio document, links its ID to a note, and returns the new audio ID.
    """
    try:
        # 1. Create the audio document using your existing function.
        # This assumes `create_audio_document` returns a dictionary of the created document.
        new_audio_doc = await create_audio_document(audio_file)

        # 2. Validate the provided note_id to prevent errors.
        if not ObjectId.is_valid(note_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"The provided note ID '{note_id}' is not a valid ObjectId."
            )

        # 3. Find the note by its ID and update it by setting the audio_id field.
        result = notes_collection.update_one(
            {"_id": ObjectId(note_id)},
            {"$set": {"audio": new_audio_doc}}
        )

        # 4. Check if any document was actually found and updated.
        if result.matched_count == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Note with ID '{note_id}' not found."
            )

        # 5. Return the ID of the new audio document as a string.
        return new_audio_doc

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


def find_notes_latest_version(note_id : str):
    note_id = ObjectId(note_id)
    note = notes_collection.find_one({"_id":note_id})
    note_versions = note["versions"]
    if note_versions is None or len(note_versions) == 0:
        return 0
    return note_versions[-1]["version_number"]
    
        