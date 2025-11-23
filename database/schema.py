
from datetime import datetime
from typing import List, Optional, Annotated, Dict
from pydantic import BaseModel, Field , ConfigDict,BeforeValidator
from bson import ObjectId
from enum import Enum

PyObjectId = Annotated[str, BeforeValidator(str)]

## versions #### 

class VersionReason(str, Enum):
    INITIAL = "initial"
    DRAFT = "draft"
    SUBMIT = "submit"

class NotesVersion(BaseModel):
    """The structured data for a version of a note."""
    version_number: int = Field(description="The version number of the note.",default=1)
    note_id: str = Field(description="The ID of the note.",default="")
    title: str = Field(description="The title of the note.",default="")
    content: str = Field(description="The content of the note.",default="")
    checks_status: Dict = Field(description="The status of the checks for this note.",default={})
    version_reason: VersionReason = Field(description="The reason for the version. Possible values are 'initial', 'draft', or 'submit'.",default=VersionReason.INITIAL)
    time_stamp: datetime = Field(description="The timestamp of the version.",default=datetime.now())


class AudioCreate(BaseModel):
    """Pydantic model for creating a new Audio document."""
    id : PyObjectId = Field(..., alias="audio_id")
    blob_name: str
    transcription_done: Optional[bool] = False
    transcripted_text: Optional[str] = None
    date_and_time: datetime = Field(default_factory=datetime.utcnow, description="Timestamp for the audio.")

# 3. Define the main Note model, now linking to the Audio document.

class NoteCreate(BaseModel):
    """Pydantic model for creating a new Note document."""
    title: Optional[str] =  None
    content: Optional[str] = None
    # This now uses PyObjectId to automatically validate the input string.
    audio: Optional[AudioCreate] = Field(default=None, description="The ID of an existing audio document to link.")
    versions: List[NotesVersion] = Field(default_factory=list, description="The versions of the note.")
    model_config = ConfigDict(
        json_encoders={ObjectId: str, datetime: lambda dt: dt.isoformat()},
        arbitrary_types_allowed=True
    )


class NoteDB(NoteCreate):
    # The 'id' field will be populated from the '_id' field in the database
    # and will be converted to a string.
    id: PyObjectId = Field(..., alias="note_id")

    # This config allows the model to be created from a dictionary
    # that has an '_id' field instead of an 'id' field.
    model_config = ConfigDict(
        populate_by_name=True, # Allows using the alias '_id'
        arbitrary_types_allowed=True, # Important for MongoDB's ObjectId
        json_encoders={datetime: lambda v: v.isoformat()} # How to encode datetime
    )

class AzureAudioSchema(BaseModel):
    # Field names should be variable names, not strings in quotes
    blob_name: Optional[str] = None
    container_name: str  # This field is required because it has no default value
    message: str = ""


class NoteDraftUpdate(BaseModel):
    """Fields that can be updated when saving a draft."""
    title: Optional[str] = None
    content: Optional[str] = None


class Workflow(BaseModel):
    "The structure output data for a content Workflow"
    name: str = Field(description="A short, title-cased, and catchy name for this workflow (e.g., 'Grammar Corrector').")
    description: str = Field(description="A concise, one-sentence description of what the workflow does.")
    system_prompt: str = Field(description="A detailed system prompt for another AI model to execute the task, instructing it to only return the modified text.")

class WorkflowExecutionResult(BaseModel):
    """The structured JSON output after executing a workflow."""
    new_text: str = Field(description="The final, modified text after applying the workflow.")
    changes_made: List[str] = Field(description="A bullet-point list summarizing the specific changes made to the original text.")

# --- Pydantic Models for Checks ---

class Check(BaseModel):
    """The structured data for a content validation check."""
    name: str = Field(description="A short, title-cased name for this check (e.g., 'Profanity Check').")
    description: str = Field(description="A concise, one-sentence description of what this check validates.")
    system_prompt: str = Field(description="A detailed system prompt for an AI model to act as a strict validator based on the user's request.")

class CheckExecutionResult(BaseModel):
    """The structured JSON output after executing a check."""
    check_passed: bool = Field(description="True if the text complies with the check, False otherwise.")
    message: str = Field(description="A clear, concise reason explaining why the check passed or failed.")


