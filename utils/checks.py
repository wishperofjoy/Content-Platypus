import os
from typing import Dict, Optional
from pydantic import BaseModel, Field
from dotenv import load_dotenv

# LangChain specific imports
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import PydanticOutputParser
from langchain_openai import ChatOpenAI
from fastapi import HTTPException, status

from database.schema import Check , CheckExecutionResult

# --- Load environment variables ---
load_dotenv()
OPEN_ROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
LLM_MODEL = "openai/gpt-4o"


# --- Logic for CREATING a new Check ---

def create_check_creation_chain():
    """Creates a LangChain chain to generate a structured check from a user's command."""
    parser = PydanticOutputParser(pydantic_object=Check)
    template_string = """
    You are an expert AI prompt engineer. Your task is to take a user's description of a content validation rule and transform it into a structured, machine-readable check definition. The goal is to create a system prompt that will instruct another AI to act as a strict validator.

    {format_instructions}

    The user's validation request is:
    "{user_action}"

    Create a system_prompt that instructs the AI to return a boolean result based on its analysis. It must be strict.
    Return ONLY the JSON object that conforms to the schema.
    """
    prompt = ChatPromptTemplate.from_template(
        template=template_string,
        partial_variables={"format_instructions": parser.get_format_instructions()},
    )
    llm = ChatOpenAI(model=LLM_MODEL, temperature=0, openai_api_base="https://openrouter.ai/api/v1", openai_api_key=OPEN_ROUTER_API_KEY)
    return prompt | llm | parser

def generate_check_from_action(user_action: str) -> Optional[Dict]:
    """Transforms a user's layman validation rule into a structured check."""
    print(f"▶️ Generating check for action: '{user_action}'...")
    check_chain = create_check_creation_chain()
    try:
        check_object = check_chain.invoke({"user_action": user_action})
        return check_object.dict()
    except Exception as e:
        print(f"❌ Error: Failed to generate check. Details: {e}")
        return None

# --- Logic for EXECUTING an existing Check ---

def execute_check(system_prompt: str, user_text: str) -> Dict:
    """Executes a validation check on a piece of text and returns the result."""
    
    parser = PydanticOutputParser(pydantic_object=CheckExecutionResult)
    template_string = """
    You are a strict content validation AI. Your sole purpose is to determine if a piece of text complies with a specific rule. You must return a boolean result and a justification.

    {format_instructions}

    --------------------
    VALIDATION RULE:
    {system_prompt}
    --------------------
    USER TEXT TO ANALYZE:
    {user_text}
    --------------------

    Now, provide the final JSON object with your verdict and reasoning.
    """
    prompt = ChatPromptTemplate.from_template(
        template=template_string,
        partial_variables={"format_instructions": parser.get_format_instructions()},
    )
    llm = ChatOpenAI(model=LLM_MODEL, temperature=0.1, openai_api_base="https://openrouter.ai/api/v1", openai_api_key=OPEN_ROUTER_API_KEY)
    chain = prompt | llm | parser

    try:
        result_object = chain.invoke({
            "system_prompt": system_prompt,
            "user_text": user_text
        })
        return result_object.dict()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to execute check or parse LLM output: {e}"
        )