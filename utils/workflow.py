from openai import OpenAI 
from dotenv import load_dotenv
import os
from typing import Dict
from pydantic import BaseModel, Field, ValidationError
from database.schema import Workflow, WorkflowExecutionResult
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import PydanticOutputParser
from langchain_openai import ChatOpenAI
from utils.output_parser import OutputFixingParser
from fastapi import status,HTTPException
load_dotenv()

OPEN_ROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
LLM_MODEL = "openai/gpt-4o"


def create_workflow_creation_chain():
    """
    Creates a LangChain chain that generates a structured workflow
    from a user's simple command using OpenRouter.
    """
    # --- 2. Set up the Output Parser ---
    # The parser uses the Pydantic model to get formatting instructions.
    workflow_parser = PydanticOutputParser(pydantic_object=Workflow)

    # --- 3. Create the Prompt Template ---
    # The template includes the user's action and the parser's format instructions.
    template_string = """
    You are an expert AI prompt engineer. Your task is to take a user's simple, ambiguous description of a content manipulation task and transform it into a structured, machine-readable workflow definition.

    {format_instructions}

    The user's request is:
    "{user_action}"

    Return ONLY the JSON object that conforms to the schema. Do not add any introductory text, apologies, or markdown formatting like ```json.
    """
    prompt = ChatPromptTemplate.from_template(
        template=template_string,
        partial_variables={"format_instructions": workflow_parser.get_format_instructions()},
    )

    # --- 4. Initialize the LLM (Using ChatOpenAI with OpenRouter) ---
    # This is the key change. We use ChatOpenAI and provide the base_url
    # and api_key to point it to OpenRouter's service.
    llm = ChatOpenAI(
        model=LLM_MODEL,
        temperature=0,
        openai_api_base="https://openrouter.ai/api/v1",
        openai_api_key=OPEN_ROUTER_API_KEY
    )

    # --- 5. Add a parser that can automatically fix JSON formatting errors ---
    output_fixing_parser = OutputFixingParser.from_llm(
        parser=workflow_parser, 
        llm=llm
    )

    # --- 6. Build the Chain ---
    # The chain pipes the components together: prompt -> llm -> output_fixing_parser
    chain = prompt | llm | output_fixing_parser
    
    return chain


def generate_workflow_from_action(user_action: str) -> Dict | None:
    """
    Transforms a user's layman action into a structured workflow for an LLM.

    Args:
        user_action: A string describing the desired action (e.g., "fix grammar").

    Returns:
        A dictionary representation of the Workflow Pydantic object or None on failure.
    """
    if not isinstance(user_action, str) or not user_action.strip():
        raise ValueError("User action must be a non-empty string.")

    print(f"▶️ Generating workflow for action: '{user_action}'...")
    workflow_chain = create_workflow_creation_chain()
    
    try:
        workflow_pydantic_object = workflow_chain.invoke({"user_action": user_action})
        return workflow_pydantic_object.dict()
    except ValidationError as e:
        print(f"\n❌ Error: Failed to validate and parse the LLM's output after attempting a fix.")
        print(f"   Details: {e}")
        return None


def execute_workflow(action_system_prompt: str, user_text: str) -> Dict:
    """
    Fetches a workflow, applies its system_prompt to user text, and returns
    the modified text along with a list of changes in a structured format.

    Args:
        workflow_id: The ID of the workflow to execute.
        user_text: The text content to be modified by the workflow.

    Returns:
        A dictionary conforming to the ExecutionResult Pydantic model.
    
    Raises:
        HTTPException: If the workflow is not found or if the LLM fails.
    """
    # --- 2. Fetch the workflow's system prompt from the database ---
    # The get_workflow_by_id function already raises HTTPException if not found
    
    # --- 3. Set up the LangChain components ---
    workflow_parser = PydanticOutputParser(pydantic_object=WorkflowExecutionResult)

    template_string = """
    You are a powerful content modification AI. Your task is to execute a specific instruction set on a piece of text and then report on your work.

    First, carefully follow the instructions in the "ACTION SYSTEM PROMPT" to modify the "USER TEXT".
    Second, after you have generated the modified text, you MUST provide a summary of the changes you made.

    {format_instructions}

    --------------------
    ACTION SYSTEM PROMPT:
    {action_system_prompt}
    --------------------
    USER TEXT:
    {user_text}
    --------------------

    Now, provide the final JSON object containing the modified text and the summary of changes.
    """

    prompt = ChatPromptTemplate.from_template(
        template=template_string,
        partial_variables={"format_instructions": workflow_parser.get_format_instructions()},
    )

    llm = ChatOpenAI(
        model=LLM_MODEL,
        temperature=0.7, # Slightly higher temp for more creative change summaries
        openai_api_base="https://openrouter.ai/api/v1",
        openai_api_key=OPEN_ROUTER_API_KEY
    )

    output_fixing_parser = OutputFixingParser.from_llm(
        parser=workflow_parser, 
        llm=llm
    )

    # --- 4. Build and invoke the chain ---
    chain = prompt | llm | output_fixing_parser

    try:
        result_object = chain.invoke({
            "action_system_prompt": action_system_prompt,
            "user_text": user_text
        })
        return result_object.dict()
    except Exception as e:
        # Catch potential parsing or API errors from the chain
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to execute workflow or parse LLM output: {e}"
        )
