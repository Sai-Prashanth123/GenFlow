# Conversation AI Backend

This is a FastAPI backend service that handles PDF text extraction and Azure OpenAI-powered conversations based on document content.

## Features

- PDF text extraction using PyPDF2
- Azure OpenAI integration for document-based conversations
- Knowledge base limited to the content from uploaded documents
- API endpoints for document processing and chat functionality

## Setup

1. Create a virtual environment:
   ```bash
   python -m venv venv
   ```

2. Activate the virtual environment:
   - Windows:
     ```bash
     .\venv\Scripts\activate
     ```
   - macOS/Linux:
     ```bash
     source venv/bin/activate
     ```

3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. Create a `.env` file based on `env.example`:
   ```bash
   cp env.example .env
   ```

5. The Azure OpenAI API credentials are already configured in the code and env.example file. If you need to use different credentials, update them in the `.env` file:
   ```
   AZURE_API_KEY=your_azure_api_key_here
   AZURE_ENDPOINT=your_azure_endpoint_here
   AZURE_API_VERSION=2024-02-15-preview
   AZURE_DEPLOYMENT=your_deployment_name
   PORT=8000
   ```

## Running the Server

Start the FastAPI server:

```bash
python main.py
```

or

```bash
uvicorn main:app --reload
```

The server will start at http://localhost:8000

## API Endpoints

- `GET /`: Health check endpoint
- `POST /api/extract-pdf`: Upload and process a PDF file
- `POST /api/chat`: Send a message to the AI and get a response based on the document
- `GET /api/knowledge-base/summary`: Get a summary of the current knowledge base

## Azure OpenAI Integration

This backend uses Azure OpenAI services instead of regular OpenAI. The Azure OpenAI client is configured with:

- Endpoint: https://agentplus.openai.azure.com/
- Model: gpt-4o
- Deployment: gpt-4o
- API Version: 2024-02-15-preview

The Azure OpenAI service is used to:
1. Generate summaries of uploaded documents
2. Provide context-aware responses based on document content
3. Limit knowledge to only what's in the document

## Frontend Integration

The backend is designed to work with the React frontend in the `learnwise-avatar-academy` project. It handles the PDF uploads and chat functionality for the AI tutor interface.

## Development

The code is structured as follows:

- `main.py`: The FastAPI application and endpoints
- `pdf_processor.py`: PDF text extraction functionality
- `openai_service.py`: Azure OpenAI API integration for chat and summarization 