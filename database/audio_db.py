from database.db import database
from datetime import datetime
from utils.audio import create_upload_file
from fastapi import  HTTPException,status
from bson import ObjectId

__COLLECTION_NAME__ = "audio"

audio_collection  =  database[__COLLECTION_NAME__]

async def create_audio_document(file_data):

    try:
        response = await create_upload_file(file_data)
        date_time = datetime.utcnow()
        try:
            result = audio_collection.insert_one({
                "blob_name":response["blob_name"],
                "transcription_done":False,
                "transcripted_text":None,
                "date_and_time":date_time
            })
            audio_object = audio_collection.find_one({"_id": result.inserted_id})
            audio_object["audio_id"] = str(audio_object["_id"])
            del audio_object["_id"]
        except Exception as ex:
            raise HTTPException(status_code=500,detail = f"Audio was not added to the db. Try Again!! {ex}")
        
    except Exception as ex:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            details = "An unexpected error occurred on the server"
        )
    return audio_object
    
def get_audio_document(audio_id: str) -> dict:
    """
    Fetches a single audio document from MongoDB by its ID.
    Raises HTTPException if the ID is invalid or the document is not found.
    """
    if not ObjectId.is_valid(audio_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid audio ID format.")
    
    audio_doc = audio_collection.find_one({"_id": ObjectId(audio_id)})
    
    if not audio_doc:
        return None
        
    return audio_doc

def update_audio_document_with_transcript(audio_id: str, final_transcript: str):
    """

    Updates an audio document with the final transcript and sets transcription_done to True.
    """
    try:
        result = audio_collection.update_one(
            {"_id": ObjectId(audio_id)},
            {"$set": {"transcribed_text": final_transcript, "transcription_done": True}}
        )
    except Exception as ex:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,detail="Transcription was not successfully added to the audio doc")

