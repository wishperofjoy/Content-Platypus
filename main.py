from fastapi import FastAPI,File,UploadFile,status, HTTPException
from database.schema import  NoteDraftUpdate, NoteStatus
from utils.audio import  generate_sas_url, download_blob
from database.audio_db import create_audio_document, get_audio_document, update_audio_document_with_transcript
from database.notes_db import add_new_note,get_all_notes_from_db,add_audio_to_note_in_db, find_note, update_note
from database.workflow import get_workflow_by_id, list_workflows, add_workflow_to_db
from database.checks import add_check_to_db , list_checks
from database.schema import NoteDB, WorkflowExecutionResult
from utils.checks import generate_check_from_action, execute_check
from utils.workflow import generate_workflow_from_action , execute_workflow
from typing import List
from bson import ObjectId
from speech import transcribe_stream_with_callbacks
from datetime import datetime

app = FastAPI()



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
    
    if existing_note.get("status") == NoteStatus.SUBMITTED.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This note has already been submitted and cannot be edited"
        )
    
    update_payload = note_data.model_dump(exclude_unset=True)
    
    print(update_payload)
    
    update_payload["status"] = NoteStatus.DRAFT.value
    update_payload["date_of_last_edit"] = datetime.utcnow()

    try:
        update_note(obj_id,update_payload)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not update the note due to a database error."
        )
    # this to do here ,
    # first check if the note already exist
    # if it exist then continue and so not then throw and error
    # take all the data if update the note, whatever value is null don't update them  
    return {"type":"success","message" : "The Draft has been made"}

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

    

## To Do 

# Now do for checks 

#add checks - 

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
    


# list down all the checks 

# run checks - 



## Implementing the websockets to here 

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