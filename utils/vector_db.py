from pymilvus import MilvusClient, model
from typing import List, Dict, Any
# Assuming Note is imported from schema.py and is the Pydantic model
from database.schema import Note 

DATABASE_NAME = "milvus_demo.db"
COLLECTION_NAME = "demo"
COLLECTIONS_DIMENSION = 768

# Database collection setup 
client = MilvusClient(DATABASE_NAME)

# --- Best Practice: Define schema explicitly when creating collection ---
if not client.has_collection(collection_name=COLLECTION_NAME):
    # Milvus requires a primary key field ('id') and a vector field ('vector').
    client.create_collection(
        collection_name=COLLECTION_NAME,
        dimension=COLLECTIONS_DIMENSION,
        # Setting a primary key field and a field to store the note's ID
        schema=[
            {"name": "id", "type": "int64", "is_primary": True, "auto_id": True},
            {"name": "note_id", "type": "varchar", "max_length": 128},
            {"name": "vector", "type": "float_vector", "dim": COLLECTIONS_DIMENSION},
            {"name": "tags", "type": "array", "element_type": "varchar", "max_capacity": 512,"max_length":128},
            {"name": "note", "type": "varchar", "max_length": 4096} # Increased length for full object
        ],
        index_params={
            "field_name": "vector", 
            "metric_type": "COSINE", 
            "index_type": "AUTOINDEX"
        }
    )
    print(f"Collection '{COLLECTION_NAME}' created.")
else:
    print(f"Collection '{COLLECTION_NAME}' already exists.")
    
# Initialize the embedding function
embedding_model = model.DefaultEmbeddingFunction()


def add_notes(note: Note) -> Dict[str, Any]:
    """
    Encodes a single note object and inserts the vector and the JSON payload 
    of the entire note into the Milvus collection.
    """

    # 1. Prepare Text for Embedding
    tags_string = ", ".join(note.tags)
    text_to_embed = f"Title: {note.title}. Tags: {tags_string}. Content: {note.content}"
    
    # 2. Generate Vector
    vectors = embedding_model.encode_document(text_to_embed)
    
    if not vectors or not vectors[0]:
        raise ValueError("Embedding model returned an empty vector.")
        
    single_vector = vectors[0]
    
    note_json_string = note.model_dump_json(by_alias=True)
    
    entity_to_insert = {
        "note_id": note.note_id,
        "vector": single_vector,
        "note": note_json_string,
        "tags":note.tags
    }
    
    data_list = [entity_to_insert] 
    
    res = client.insert(
        collection_name=COLLECTION_NAME,
        data=data_list
    )
    
    print(f"Successfully inserted note {note.note_id}. Result: {res}")
    return res



def search_notes(
    query_text: str, 
    tags_to_filter: List[str], 
    top_k: int = 10
) -> List[Dict[str, Any]]:
    query_vector = embedding_model.encode_query(query_text)[0]
    
    filter_clauses = [f"tags contains '{tag}'" for tag in tags_to_filter]
    combined_filter_expression = " or ".join(filter_clauses)
    
    print(f"Applying filter expression: {combined_filter_expression}")
    
    results = client.search(
        collection_name=COLLECTION_NAME,
        data=[query_vector],  # The query vector
        filter=combined_filter_expression, # The metadata filter
        output_fields=["note_id", "note", "tags"], # Fields to retrieve for the results
        limit=top_k
    )

    processed_results = []
    
    for hit in results[0]:
        
        try:
            full_note = Note.model_validate_json(hit["entity"]["note"])
        except Exception as e:
            print(f"Error validating JSON for note_id {hit['entity']['note_id']}: {e}")
            full_note = None

        processed_results.append({
            "score": hit["score"],
            "note_id": hit["entity"]["note_id"],
            "full_note": full_note.model_dump(by_alias=True) if full_note else hit["entity"]["note"],
            "matched_tags": hit["entity"]["tags"]
        })
        
    return processed_results
