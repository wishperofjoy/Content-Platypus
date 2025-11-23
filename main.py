from fastapi import FastAPI,File,UploadFile,status, HTTPException
from database.schema import  NoteDraftUpdate, NotesVersion, VersionReason
from utils.audio import  generate_sas_url, download_blob
from database.audio_db import get_audio_document, update_audio_document_with_transcript
from database.notes_db import add_new_note,get_all_notes_from_db,add_audio_to_note_in_db, find_note, find_notes_latest_version, notes_collection
from database.workflow import get_workflow_by_id, list_workflows, add_workflow_to_db
from database.checks import add_check_to_db , list_checks
from database.schema import NoteDB, WorkflowExecutionResult
from utils.checks import generate_check_from_action, execute_check
from utils.workflow import generate_workflow_from_action , execute_workflow
from typing import List
from bson import ObjectId
from speech import transcribe_stream_with_callbacks
from datetime import datetime
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, replace "*" with your frontend's origin
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/notes/add_note",response_model=NoteDB,status_code=status.HTTP_201_CREATED)
def add_note():
    result =  add_new_note()
    return result

@app.get("/notes/get_all_notes",response_model=List[NoteDB],status_code=status.HTTP_200_OK)
def get_all_notes():
    return get_all_notes_from_db()

@app.get("/audio/generate-sas-url/{blob_name}")
async def get_audio_stream_url(blob_name:str):
    return await generate_sas_url(blob_name)

@app.post("/audio/add_audio_to_note")
async def add_audio_to_note(note_id:str,audio_file:UploadFile = File(...)):
    result = await add_audio_to_note_in_db(note_id,audio_file)
    return result


## Completed via websockets 
# @app.get("/audio/get_transcription")
# async def get_transcription(audio_id:str):
#     return "hey"

@app.post("/notes/save_draft/{note_id}",status_code=status.HTTP_200_OK)
async def add_notes_draft(note_id:str,note_data:NoteDraftUpdate):

    try:
        obj_id = ObjectId(note_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Invalid note ID format")
    
    existing_note = find_note(obj_id)

    print(existing_note)

    if not existing_note:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Note with Id {note_id} not found"
        )
    
    update_payload = note_data.model_dump(exclude_unset=True)

    new_note_version = find_notes_latest_version(note_id) + 1

    new_note = NotesVersion(
        version_number = new_note_version,
        note_id = note_id,
        title = update_payload.get("title", update_payload["title"]),
        content = update_payload.get("content", update_payload["content"]),
        checks_status = {},
        version_reason = VersionReason.DRAFT,
        time_stamp = datetime.now()
    )

    try:
        result = notes_collection.update_one(
            {"_id": obj_id},
            {"$set": update_payload, "$push": {"versions": new_note.model_dump()}},
            upsert=False
        )
        
        if result.matched_count == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Note not found"
            )
        
        # Fetch the updated note
        updated_note = notes_collection.find_one({"_id": obj_id})
        if updated_note:
            updated_note["note_id"] = str(updated_note.pop("_id"))
            return updated_note
        
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Note not found after update"
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Could not update the note due to a database error. {e}"
        )


## Needs to be implemented 
@app.post("/notes/submit")
async def notes_submit():
    return "hey"

@app.post("/workflow/add_workflow",status_code=status.HTTP_201_CREATED)
async def add_workflow(user_action:str):
    try:
        generated_action = generate_workflow_from_action(user_action)
    except HTTPException as e:
        raise e
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Adding note failed because {e}")
    
    try:
        add_workflow_to_db(generated_action)
    except HTTPException as e:
        raise e
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Adding note failed because {e}")
    

@app.post("/workflow/run/{workflow_id}",response_model=WorkflowExecutionResult)
async def run_workflow(workflow_id:str, text_content:str):
    ## to make the 
    try:
        workflow = get_workflow_by_id(workflow_id)
        action_system_prompt = workflow["system_prompt"]
    except HTTPException as e:
        raise e
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,detail=f"Database issue since {e}")

    try:
        # The execute_workflow function is designed to be called with the ID.
        # It handles fetching the workflow and raises its own HTTPExceptions
        # on failure (e.g., 404 Not Found), which FastAPI will process correctly.
        result = execute_workflow(action_system_prompt,text_content)
        return result
    except HTTPException as e:
        # Re-raise the exception if it's already an HTTPException
        # This allows our functions to control the error response.
        raise e
    except Exception as e:
        # This is a fallback for any other unexpected server errors.
        print(f"An unexpected error occurred in run_workflow: {e}")
        raise HTTPException(status_code=500, detail=f"An unexpected server error occurred: {e}")


@app.get("/workflow/list")
async def list_all_workflows():
    try:
        return list_workflows()
    except HTTPException as e:
        raise e
    except Exception as e:
        raise HTTPException(status = status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Internal error {e}")

    

@app.post("/checks/add",status_code=status.HTTP_201_CREATED)
def add_checks(check_text : str):
    try:
        result = generate_check_from_action(check_text)
    except HTTPException as e:
        raise e 
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Error because {e}")
    
    try:
        add_check_to_db(result)
    except HTTPException as e:
        raise e
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Error because {e}")

@app.get("/check/list")
async def list_all_checks():
    try:
        return list_checks()
    except HTTPException as e:
        raise e
    except Exception as e:
        raise HTTPException(status = status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Internal error {e}")
    pass
    

from fastapi import WebSocket, WebSocketDisconnect, APIRouter
router = APIRouter()

@app.websocket("/ws/transcribe/{audio_id}")
async def transcribe_endpoint(websocket:WebSocket,audio_id:str):
    await websocket.accept()

    try:
        if not ObjectId.is_valid(audio_id):
            await websocket.send_json({"status":"error","message":"Invalid audio ID"})
            return
        
        audio_doc = get_audio_document(audio_id)

        if not audio_doc:
            await websocket.send_json({"status":"error","message":"Audio not found"})
            return 
    
        blob_name = audio_doc.get("blob_name")
        audio_bytes = download_blob(blob_name=blob_name)

        full_transcript_parts = []

        async def on_recognizing(evt):
            # Callback to send intermediate progress to the client
            await websocket.send_json({"status": "progress", "text": evt.result.text})

        def on_recognized(evt):
            # Callback to build the final transcript
            full_transcript_parts.append(evt.result.text)

        await transcribe_stream_with_callbacks(audio_bytes, on_recognizing, on_recognized)

        final_text = " ".join(full_transcript_parts)

            # 4. After completion, update the database using our database module
        update_audio_document_with_transcript(audio_id, final_text)

            # 5. Send a final "complete" message to the client
        await websocket.send_json({"status": "complete", "text": final_text})

    except WebSocketDisconnect:
        print(f"Client for {audio_id} disconnected.")
    except Exception as e:
        await websocket.send_json({"status": "error", "message": str(e)})
    finally:
        await websocket.close()


@app.websocket("/ws/run_all_checks")
async def websocket_run_all_checks(websocket: WebSocket):
    """
    WebSocket endpoint to run all validation checks on a piece of text.
    - Each connection is handled independently.
    """
    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_json()
            user_text = data.get("text_content")

            if user_text is None:
                await websocket.send_json({"status": "error", "message": "Invalid message. 'text_content' is required."})
                continue

            all_checks = list_checks()
            overall_result = True

            for check in all_checks:
                try:
                    check_prompt = check["system_prompt"]
                    
                    result = execute_check(check_prompt, user_text=user_text)
                    check_id = str(check["_id"])

                    if result.get("check_passed"):
                        await websocket.send_json({
                            "status": True,
                            "check_id": check_id,
                            "result": result
                        })
                    else:
                        overall_result = False
                        await websocket.send_json({
                            "status": False,
                            "check_id": check_id,
                            "result": result
                        })
                        break  # Stop on the first failure

                except Exception as e:
                    overall_result = False
                    await websocket.send_json({"status": "error", "check_id": check.get('id'), "message": str(e)})
                    break  # Stop on error

            await websocket.send_json({"status": "finished", "all_checks_passed": overall_result})

    except WebSocketDisconnect:
        print(f"Client disconnected: {websocket.client.host}")



@app.post("/api/run_all_checks")
async def api_run_all_checks(note_id:str,title:str,user_text: str):
    """
    API endpoint to run all validation checks on a piece of text.
    - Each connection is handled independently.
    """
    all_checks = list_checks()
    results = {"failed": [], "passed": []}

    for check in all_checks:
        try:
            check_prompt = check["system_prompt"]
            result = execute_check(check_prompt, user_text=user_text)
            check_id = str(check["check_id"])

            if result.get("check_passed"):
                results["passed"].append({
                    "status": True,
                    "check_id": check_id,
                    "result": result["message"]
                })
            else:
                results["failed"].append({
                    "status": False,
                    "check_id": check_id,
                    "result": result["message"]
                })

    
        except Exception as e:
            results["failed"].append({"status": "error", "check_id": check.get('id'), "message": str(e)})

    if len(results["failed"]) == 0:
        check_status = True
    else:
        check_status = False

    # now that the results are here , we will make the versioning to be done here 
    latest_version = find_notes_latest_version(note_id=note_id)
    new_note_verion = NotesVersion(
        version_number=latest_version+1,
        note_id=note_id,
        title=title,
        content=user_text,
        checks_status=results,
        version_reason=VersionReason.SUBMIT,
        time_stamp=datetime.now()
    )

    update_payload = {
        "title": title,
        "content": user_text,
    }

    try:
        # Convert the NotesVersion object to a dictionary before storing in MongoDB
        new_note_version_dict = new_note_verion.model_dump()
        result = notes_collection.update_one(
            {"_id": ObjectId(note_id)}, 
            {"$set": update_payload, "$push": {"versions": new_note_version_dict}}
        )
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Error because {e}")

    updated_note = notes_collection.find_one({"_id": ObjectId(note_id)})

    if updated_note:
        updated_note["note_id"] = str(updated_note.pop("_id"))
    else:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Note with Id {note_id} not found")

    return {"status": check_status, "results": results}



@app.get("/api/notes/{note_id}")
async def api_get_note_by_id(note_id: str):
    """
    API endpoint to get a note by its ID.
    """
    note = find_note(note_id=ObjectId(note_id))

    if note:
        note["note_id"] = str(note.pop("_id"))
        # Ensure versions have checks_status as dict
        if "versions" in note and note["versions"]:
            for version in note["versions"]:
                if isinstance(version.get("checks_status"), list):
                    version["checks_status"] = {}
    else:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Note with Id {note_id} not found")

    return note



@app.get("/api/get_all_versions")
async def api_get_all_note_versions():
    """
    API endpoint to get all the versions of all the notes.
    """
    notes = list(notes_collection.find())
    result = []

    note_versions = []
    for note in notes:
        note["note_id"] = str(note.pop("_id"))
        
        for version in note.get("versions", []):
            # Ensure checks_status is a dictionary
            checks_status = version.get("checks_status", {})
            if isinstance(checks_status, list):
                checks_status = {}
                
            version_data = {
                "note_id": note["note_id"],
                "version_number": version["version_number"],
                "title": version["title"],
                "content": version["content"],
                "checks_status": checks_status,
                "version_reason": version.get("version_reason", ""),
                "time_stamp": str(version.get("time_stamp", ""))
            }
            
            # Handle version_reason if it's an Enum
            if hasattr(version.get("version_reason"), "value"):
                version_data["version_reason"] = version["version_reason"].value
                
            note_versions.append(version_data)
            
        

    return note_versions
