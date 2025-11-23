
import os
import uuid
import magic  # Import the python-magic library
from datetime import datetime, timedelta
from fastapi import  File, UploadFile, HTTPException
from azure.storage.blob import BlobServiceClient , generate_blob_sas, BlobSasPermissions
from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError
from dotenv import load_dotenv

load_dotenv()

STORAGE_ACCOUNT_NAME = os.getenv("STORAGE_ACCOUNT_NAME")
STORAGE_ACCOUNT_KEY = os.getenv("STORAGE_ACCOUNT_KEY")
CONNECTION_STRING = os.getenv("AUDIO_CONNECTION_STRING")
CONTAINER_NAME = "audio"

ALLOWED_AUDIO_MIME_TYPES = [
    "audio/mpeg",  # .mp3
    "audio/wav",   # .wav
    "audio/x-wav", # .wav (alternative)
    "audio/ogg",   # .ogg
    "audio/flac",  # .flac
    "audio/aac",   # .aac
]


def upload_blob_with_unique_name(file_data, connection_string=CONNECTION_STRING, container_name=CONTAINER_NAME):
    """
    Generates a unique name for a blob, uploads the file data, and handles potential
    name collisions by retrying.

    Args:
        file_data (bytes): The binary data of the file to upload.
        original_filename (str): The original name of the file (e.g., "my_audio.mp3").
        connection_string (str): The connection string to the Azure Storage account.
        container_name (str): The name of the blob container.

    Returns:
        dict: A dictionary containing the result of the operation, including a status code.
    """
    blob_service_client = BlobServiceClient.from_connection_string(connection_string)

    try:
        # First, check if the container exists. This fails fast if the container is missing.
        blob_service_client.get_container_client(container_name).get_container_properties()
    except ResourceNotFoundError:
        error_message = f"Container '{container_name}' does not exist."
        print(error_message)
        return {
            "blob_name": None,
            "container_name": container_name,
            "message": error_message,
            "status_code": 404
        }
    except Exception as ex:
        # Handle other potential connection errors
        error_message = f"An unexpected error occurred while connecting to the container: {ex}"
        print(error_message)
        return {
            "blob_name": None,
            "container_name": container_name,
            "message": error_message,
            "status_code": 500
        }

    try:
        # Get the base filename and extension to create a unique name

        upload_successful = False
        uploaded_blob_name = None

        while not upload_successful:
            # Generate a unique blob name while preserving the extension
            unique_blob_name = f"{uuid.uuid4()}"
            blob_client = blob_service_client.get_blob_client(container=container_name, blob=unique_blob_name)

            try:
                # Upload the file data. The overwrite=False behavior is default.
                blob_client.upload_blob(file_data)
                
                print(f"Successfully uploaded'{unique_blob_name}' in container '{container_name}'.")
                
                uploaded_blob_name = blob_client.blob_name
                upload_successful = True

            except ResourceExistsError:
                # This is extremely unlikely with UUIDs but is handled just in case.
                print(f"Blob name '{unique_blob_name}' already existed. Generating a new name and retrying.")
                pass

        return {
            "blob_name": uploaded_blob_name,
            "container_name": container_name,
            "message": "File uploaded successfully.",
            "status_code": 201  # 201 Created is more appropriate for a successful resource creation
        }

    except Exception as ex:
        error_message = f"An unexpected error occurred during file upload: {ex}"
        print(error_message)
        return {
            "blob_name": None,
            "container_name": container_name,
            "message": error_message,
            "status_code": 500 # 500 for a generic internal server error
        }


async def create_upload_file(file: UploadFile):
    """
    Validates that the uploaded file is a supported audio format and then uploads it 
    to Azure Blob Storage.

    - **file**: The audio file to upload (e.g., .mp3, .wav, .ogg).
    """
    # --- File Validation Logic ---

    # 1. First, check the Content-Type header provided by the client
    if file.content_type not in ALLOWED_AUDIO_MIME_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type: '{file.content_type}'. Allowed types are: {', '.join(ALLOWED_AUDIO_MIME_TYPES)}"
        )

    # 2. Read file content to perform a more reliable check using magic numbers
    file_contents = await file.read()
    if not file_contents:
        raise HTTPException(status_code=400, detail="File is empty.")

    # 3. Use python-magic to detect the actual MIME type from the file's content
    detected_mime_type = magic.from_buffer(file_contents, mime=True)
    if detected_mime_type not in ALLOWED_AUDIO_MIME_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"File content validation failed. Detected MIME type is '{detected_mime_type}', which is not allowed."
        )

    # --- Upload Logic ---

    # If validation passes, call the utility function to upload the blob
    result = upload_blob_with_unique_name(
        file_data=file_contents,
        connection_string=CONNECTION_STRING,
        container_name=CONTAINER_NAME
    )

    # Check the status code from the utility function and respond accordingly
    status_code = result.get("status_code")
    if status_code == 201:
        return result
    elif status_code == 404:
        raise HTTPException(status_code=404, detail=result.get("message"))
    else:
        raise HTTPException(status_code=500, detail=result.get("message"))
    

async def generate_sas_url(blob_name:str):
    blob_service_client = BlobServiceClient.from_connection_string(CONNECTION_STRING)

    account_name = blob_service_client.account_name

    sas_token = generate_blob_sas(
        account_name = account_name,
        container_name=CONTAINER_NAME,
        blob_name=blob_name,
        account_key=STORAGE_ACCOUNT_KEY,
        permission=BlobSasPermissions(read=True),
        expiry=datetime.utcnow()+timedelta(hours = 1)
        )
    
    blob_url_with_sas = (
            f"https://{account_name}.blob.core.windows.net/{CONTAINER_NAME}/{blob_name}?{sas_token}"
        )
    
    return {"url":blob_url_with_sas}


def download_blob(blob_name:str,connection_string = CONNECTION_STRING):
    # Create the BlobServiceClient object which will be used to create a container client
    blob_service_client = BlobServiceClient.from_connection_string(connection_string)

    # Get a reference to a container
    container_client = blob_service_client.get_container_client(CONTAINER_NAME)

    # Get a reference to a blob
    blob_client = container_client.get_blob_client(blob=blob_name)

    # Download the blob
    audio_bytes = blob_client.download_blob().readall()

    return audio_bytes