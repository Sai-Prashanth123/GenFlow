import os
import logging
from fastapi import FastAPI, UploadFile, File, HTTPException, Form, Depends, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from typing import Optional, Dict, Any, List
import uvicorn
from openai import AzureOpenAI

from pdf_processor import PDFProcessor
from openai_service import OpenAIService

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="Conversation AI API",
    description="API for PDF extraction and AI conversation based on document content",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins for now (change in production)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Azure OpenAI credentials
endpoint = "https://agentplus.openai.azure.com/"
model_name = "gpt-4o"
deployment = "gpt-4o"
subscription_key = "1TPW16ifwPJccSiQPSHq63nU7IcT6R9DrduIHBYwCm5jbUWiSbkLJQQJ99BDACYeBjFXJ3w3AAABACOG3Yia"
api_version = "2024-02-15-preview"

# Initialize Azure OpenAI client
client = AzureOpenAI(
    api_version=api_version,
    azure_endpoint=endpoint,
    api_key=subscription_key,
)

# Initialize OpenAI service with Azure client
openai_service = OpenAIService(
    client=client,
    deployment=deployment,
    model=model_name
)

@app.get("/")
async def root():
    """Health check endpoint."""
    return {"status": "online", "service": "Conversation AI API"}

@app.post("/api/extract-pdf")
async def extract_pdf(file: UploadFile = File(...)):
    """
    Extract text from a PDF file and set it as the AI's knowledge base.
    
    Args:
        file: The PDF file to process
        
    Returns:
        JSON with extraction results and confirmation
    """
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="File must be a PDF")
    
    try:
        # Read file content
        file_bytes = await file.read()
        
        # Process PDF and extract text
        extraction_result = await PDFProcessor.extract_text(file_bytes)
        
        # Set the extracted text as the knowledge base
        openai_service.set_knowledge_base(extraction_result["text"])
        
        # Generate a summary for preview
        summary = openai_service.get_knowledge_base_summary()
        
        return {
            "message": "PDF processed successfully",
            "filename": file.filename,
            "text_length": len(extraction_result["text"]),
            "num_pages": extraction_result["num_pages"],
            "text": extraction_result["text"][:1000] + "...",  # First 1000 chars for preview
            "summary": summary,
            "note": "The AI will ONLY answer questions about information contained in this document. It will not provide general knowledge or answer questions outside the document scope."
        }
    except Exception as e:
        logger.error(f"Error processing PDF: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error processing PDF: {str(e)}")

@app.post("/api/chat")
async def chat(message: Dict[str, Any] = Body(...)):
    """
    Get an AI response based on the document's knowledge base.
    
    Args:
        message: Dict containing user message
        
    Returns:
        AI response based on the document's content
    """
    user_message = message.get("message", "")
    if not user_message:
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    
    try:
        # Get response from OpenAI
        response = await openai_service.get_response(user_message)
        
        return response
    except Exception as e:
        logger.error(f"Error getting AI response: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting AI response: {str(e)}")

@app.get("/api/knowledge-base/summary")
async def get_knowledge_base_summary():
    """
    Get a summary of the current knowledge base.
    
    Returns:
        Summary of the loaded document
    """
    try:
        summary = openai_service.get_knowledge_base_summary()
        return {"summary": summary}
    except Exception as e:
        logger.error(f"Error getting knowledge base summary: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting knowledge base summary: {str(e)}")

if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True) 