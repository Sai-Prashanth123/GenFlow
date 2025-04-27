import os
from openai import AzureOpenAI
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
import PyPDF2
import uuid
import tempfile
import uvicorn
import re
from typing import Optional, Dict
import asyncio
import requests
import base64

app = FastAPI()

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allows all origins
    allow_credentials=True,
    allow_methods=["*"],  # Allows all methods
    allow_headers=["*"],  # Allows all headers
)

# Azure OpenAI credentials
endpoint = "https://agentplus.openai.azure.com/"
model_name = "gpt-4o"
deployment = "gpt-4o"
subscription_key = "1TPW16ifwPJccSiQPSHq63nU7IcT6R9DrduIHBYwCm5jbUWiSbkLJQQJ99BDACYeBjFXJ3w3AAABACOG3Yia"
api_version = "2024-02-15-preview"

# Azure TTS credentials
tts_endpoint = "https://ai-ganeshpalli7794859ai875914124437.cognitiveservices.azure.com/openai/deployments/gpt-4o-mini-tts/audio/speech"
tts_api_key = "CnEhEPIrlvJx9niOq9n5WAnqCk8VS4pLowu9SruFa29cphI8FK5FJQQJ99BCACHYHv6XJ3w3AAAAACOGe6F7"
tts_api_version = "2025-03-01-preview"
tts_model = "gpt-4o-mini-tts"

client = AzureOpenAI(
    api_version=api_version,
    azure_endpoint=endpoint,
    api_key=subscription_key,
)

# In-memory cache to store processing results
summary_cache = {}
audio_cache = {}

# Function to extract text from PDF
async def extract_text_from_pdf(pdf_file: UploadFile):
    text = ""
    try:
        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            content = await pdf_file.read()
            temp_file.write(content)
            temp_file.flush()
            
            pdf_reader = PyPDF2.PdfReader(temp_file.name)
            for page_num in range(len(pdf_reader.pages)):
                text += pdf_reader.pages[page_num].extract_text() + "\n"
        
        os.unlink(temp_file.name)  # Delete the temp file
        return text
    except Exception as e:
        print(f"Error extracting text from PDF: {str(e)}")
        return None

# Function to generate level-appropriate summary using Azure OpenAI
async def generate_summary(text, level):
    if not text:
        return "No text extracted from the PDF."
    
    # Truncate text if it's too long (OpenAI has token limits)
    max_chars = 15000  # Adjust based on OpenAI's limit
    if len(text) > max_chars:
        text = text[:max_chars] + "... [text truncated due to length]"
    
    # Common instruction for all prompts
    common_instruction = """
You MUST structure your response with ALL of the following sections clearly labeled:
1. A summary section
2. A 'Key Points' section with bullet points 
3. An 'Examples' section with practical examples
4. An 'Applications' or 'Implications' section

IMPORTANT: Do NOT skip any of these sections. If you can't find examples or applications in the text,
create relevant ones based on the content and your knowledge.
"""
    
    # Adjust system prompt based on explanation level
    if level == "simple":
        system_prompt = f"""You are an educational AI tutor. Analyze the following text and create a simple, easy-to-understand summary using basic vocabulary and concepts. Explain as if to a beginner with no background in the subject.

{common_instruction}

For the 'Simple' level:
1. A brief summary (2-3 paragraphs) using simple, everyday language
2. 3-5 key points in bullet format, focusing on the most basic concepts
3. At least 2 simple, real-world examples that illustrate the main concepts
4. A simple analogy and 1-2 practical applications that help explain the central idea

Use plain language, avoid jargon, and focus on making the concepts accessible to everyone."""
    elif level == "advanced":
        system_prompt = f"""You are an educational AI tutor. Analyze the following text and create an advanced, in-depth summary that preserves technical details and nuanced understanding. Use sophisticated vocabulary and thorough explanations suitable for experts.

{common_instruction}

For the 'Advanced' level:
1. A comprehensive summary (3-4 paragraphs) that captures technical complexity
2. 5-7 key technical points in bullet format, including nuanced details
3. 2-3 advanced examples that demonstrate complex applications with technical details
4. Technical implications and potential applications with field-specific considerations

Don't shy away from using field-specific terminology and detailed explanations."""
    else:  # moderate (default)
        system_prompt = f"""You are an educational AI tutor. Analyze the following text and create a moderately detailed summary balancing clarity with depth. Use a mix of basic and technical terms with practical examples suitable for intermediate learners.

{common_instruction}

For the 'Moderate' level:
1. A balanced summary (2-3 paragraphs) that explains concepts clearly but with some depth
2. 4-6 key points in bullet format, explaining important concepts in accessible language
3. 2-3 practical examples that demonstrate the concepts with some context
4. A brief explanation of practical applications and implications

Strike a balance between accessibility and technical accuracy."""
    
    try:
        response = client.chat.completions.create(
    messages=[
                {
                    "role": "system",
                    "content": system_prompt,
                },
                {
                    "role": "user",
                    "content": f"Here is the text to analyze and summarize:\n\n{text}",
                },
    ],
            max_tokens=4000,
    temperature=0.7,
            model=deployment
        )
        
        return response.choices[0].message.content
    except Exception as e:
        print(f"Error generating summary: {str(e)}")
        return f"Error generating summary: {str(e)}"

# Function to parse the AI response into structured sections
def parse_ai_response(content: str) -> Dict[str, str]:
    result = {
        "summary": "",
        "keyPoints": "",
        "examples": "",
        "applications": ""
    }
    
    # Look for specific section headers first (most reliable method)
    section_patterns = {
        "keyPoints": [
            r'(?:^|\n)(?:\d+\.\s*)?Key Points?:?\s*([\s\S]?)(?=(?:^|\n)(?:\d+\.\s)?(?:Examples?|Applications?|Implications?|Analogy):|$)',
            r'(?:^|\n)(?:\d+\.\s*)?Main Points?:?\s*([\s\S]?)(?=(?:^|\n)(?:\d+\.\s)?(?:Examples?|Applications?|Implications?|Analogy):|$)'
        ],
        "examples": [
            r'(?:^|\n)(?:\d+\.\s*)?Examples?:?\s*([\s\S]?)(?=(?:^|\n)(?:\d+\.\s)?(?:Applications?|Implications?|Analogy):|$)'
        ],
        "applications": [
            r'(?:^|\n)(?:\d+\.\s*)?Applications?:?\s*([\s\S]?)(?=(?:^|\n)(?:\d+\.\s)?(?:Conclusion|Summary):|$)',
            r'(?:^|\n)(?:\d+\.\s*)?Implications?:?\s*([\s\S]?)(?=(?:^|\n)(?:\d+\.\s)?(?:Conclusion|Summary):|$)',
            r'(?:^|\n)(?:\d+\.\s*)?Analogy:?\s*([\s\S]?)(?=(?:^|\n)(?:\d+\.\s)?(?:Conclusion|Summary):|$)'
        ]
    }
    
    # Try to extract each section using the patterns
    for section, patterns in section_patterns.items():
        for pattern in patterns:
            match = re.search(pattern, content, re.IGNORECASE)
            if match and match.group(1).strip():
                result[section] = match.group(1).strip()
                break
    
    # First, try to extract using numbered sections
    if not all(result.values()):
        sections = re.split(r'\n\d+\.\s+', content)
        
        # If we have more than one section, the first item is likely the summary intro
        if len(sections) > 1:
            # Only set summary if it's not already set
            if not result["summary"]:
                result["summary"] = sections[0].strip()
            
            # Process each numbered section
            for section in sections[1:]:  # Skip the first which is the intro/summary
                lower_section = section.lower()
                section_start = lower_section[:30]  # Look at the beginning of the section
                
                if not result["keyPoints"] and ('key point' in section_start or 'main point' in section_start):
                    result["keyPoints"] = f"Key Points:\n\n{section.strip()}"
                elif not result["examples"] and 'example' in section_start:
                    result["examples"] = f"Examples:\n\n{section.strip()}"
                elif not result["applications"] and any(kw in section_start for kw in ['application', 'implication', 'analogy', 'practical']):
                    result["applications"] = f"Applications:\n\n{section.strip()}"
    
    # If summary is still empty, extract it
    if not result["summary"]:
        # Find text before the first numbered item
        summary_match = re.search(r'^([\s\S]*?)(?=\n\d+\.\s+|$)', content)
        if summary_match:
            result["summary"] = summary_match.group(1).strip()
    
    # If any section is still empty after our best extraction attempts,
    # generate a minimal version based on the overall content
    if not result["summary"]:
        # Take the first paragraph of content
        first_para = content.split('\n\n')[0] if '\n\n' in content else content[:500]
        result["summary"] = first_para.strip()
    
    if not result["keyPoints"]:
        # Generate key points from the content
        result["keyPoints"] = generate_section_from_content(content, "Key Points")
    
    if not result["examples"]:
        # Generate examples from the content
        result["examples"] = generate_section_from_content(content, "Examples")
    
    if not result["applications"]:
        # Generate applications from the content
        result["applications"] = generate_section_from_content(content, "Applications")
    
    # Format sections for better readability if they were auto-generated
    for key in result:
        if key != "summary" and not result[key].startswith(key):
            section_title = "Key Points" if key == "keyPoints" else key.capitalize()
            result[key] = f"{section_title}:\n\n{result[key]}"
    
    # Print the parsed sections for debugging
    print("=== PARSED CONTENT ===")
    for key, value in result.items():
        print(f"{key}: {value[:100]}..." if len(value) > 100 else f"{key}: {value}")
    
    return result

# Helper function to generate a section if it wasn't found in the content
def generate_section_from_content(content: str, section_type: str) -> str:
    # For key points, extract sentences that seem important
    if section_type == "Key Points":
        sentences = re.findall(r'[^.!?]+[.!?]', content)
        important_sentences = []
        keywords = ['important', 'key', 'main', 'significant', 'essential', 'critical']
        
        # Find sentences with keywords or that look like they contain a key point
        for sentence in sentences[:10]:  # Look at first 10 sentences
            if any(keyword in sentence.lower() for keyword in keywords):
                important_sentences.append(sentence.strip())
        
        # If we found some, format them as bullet points
        if important_sentences:
            return "• " + "\n• ".join(important_sentences[:5])
        
        # Otherwise just take the first few sentences
        return "• " + "\n• ".join([s.strip() for s in sentences[:3]])
    
    # For examples, look for patterns that might indicate examples
    elif section_type == "Examples":
        example_candidates = []
        example_patterns = [
            r'(?:for example|for instance|such as)[^.!?]+[.!?]',
            r'(?:an example|one example)[^.!?]+[.!?]'
        ]
        
        for pattern in example_patterns:
            matches = re.findall(pattern, content, re.IGNORECASE)
            example_candidates.extend(matches)
        
        if example_candidates:
            return "1. " + "\n2. ".join([e.strip() for e in example_candidates[:2]])
        
        # If no examples found, create a placeholder
        first_para = content.split('\n\n')[0] if '\n\n' in content else content[:300]
        return "Based on the content, relevant examples would include applications in various fields mentioned in the text."
    
    # For applications/implications
    elif section_type == "Applications":
        application_candidates = []
        app_patterns = [
            r'(?:can be applied|can be used|is used for|are used for)[^.!?]+[.!?]',
            r'(?:application|practical use|real-world use)[^.!?]+[.!?]'
        ]
        
        for pattern in app_patterns:
            matches = re.findall(pattern, content, re.IGNORECASE)
            application_candidates.extend(matches)
        
        if application_candidates:
            return "1. " + "\n2. ".join([a.strip() for a in application_candidates[:2]])
        
        # If no applications found, create a placeholder
        return "The concepts discussed in this text can be applied in various practical scenarios relevant to the field."
    
    # Fallback
    return f"Additional {section_type} are available in the main content."

# Background task to process text and store results
async def process_text_background(text: str, explanation_level: str, cache_key: str):
    try:
        # Generate summary
        ai_response = await generate_summary(text, explanation_level)
        
        # Log the raw AI response for debugging
        print(f"=== RAW AI RESPONSE ===\n{ai_response[:500]}...")
        
        # Parse the response into structured sections
        structured_content = parse_ai_response(ai_response)
        
        # Store in cache
        summary_cache[cache_key] = {
            "success": True,
            "fullContent": ai_response,
            "summary": structured_content["summary"],
            "keyPoints": structured_content["keyPoints"],
            "examples": structured_content["examples"],
            "applications": structured_content["applications"],
            "status": "completed"
        }
    except Exception as e:
        # Log the full error for debugging
        import traceback
        print(f"Error in process_text_background: {str(e)}")
        print(traceback.format_exc())
        
        # Store error in cache
        summary_cache[cache_key] = {
            "success": False,
            "error": str(e),
            "status": "error"
        }

# Model for text analysis request
class TextAnalysisRequest(BaseModel):
    text: str
    explanationLevel: Optional[str] = "moderate"

# Model for text-to-speech request
class TTSRequest(BaseModel):
    text: str
    voice: str = "alloy"
    cache_key: Optional[str] = None

@app.post("/api/analyze-pdf")
async def analyze_pdf(file: UploadFile = File(...), explanationLevel: str = Form("moderate"), background_tasks: BackgroundTasks = None):
    if not file.filename or not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Invalid file format. Please upload a PDF.")
    
    # Extract text from PDF
    extracted_text = await extract_text_from_pdf(file)
    if not extracted_text:
        raise HTTPException(status_code=500, detail="Could not extract text from PDF")
    
    # Generate a cache key
    cache_key = str(uuid.uuid4())
    
    # Initialize cache entry with 'processing' status
    summary_cache[cache_key] = {
        "status": "processing"
    }
    
    # Start background processing
    background_tasks.add_task(process_text_background, extracted_text, explanationLevel, cache_key)
    
    # Return immediate response with cache key
    return {
        "success": True,
        "message": "PDF is being processed",
        "cache_key": cache_key
    }

@app.post("/api/analyze-text")
async def analyze_text(request: TextAnalysisRequest, background_tasks: BackgroundTasks = None):
    # Generate a cache key
    cache_key = str(uuid.uuid4())
    
    # Initialize cache entry with 'processing' status
    summary_cache[cache_key] = {
        "status": "processing"
    }
    
    # Start background processing
    background_tasks.add_task(process_text_background, request.text, request.explanationLevel, cache_key)
    
    # Return immediate response with cache key
    return {
        "success": True,
        "message": "Text is being processed",
        "cache_key": cache_key
    }

@app.get("/api/get-analysis/{cache_key}")
async def get_analysis(cache_key: str):
    if cache_key not in summary_cache:
        raise HTTPException(status_code=404, detail="Analysis not found. The key may be invalid or the analysis has expired.")
    
    result = summary_cache[cache_key]
    
    if result.get("status") == "processing":
        return {
            "success": True,
            "status": "processing",
            "message": "Analysis is still being processed."
        }
    elif result.get("status") == "error":
        return {
            "success": False,
            "status": "error",
            "message": result.get("error", "An unknown error occurred.")
        }
    
    return result

@app.post("/api/text-to-speech")
async def text_to_speech(request: TTSRequest):
    """
    Convert text to speech using Azure's GPT-4o-mini-tts
    """
    try:
        # Check if we have this audio in cache
        cache_key = request.cache_key
        if cache_key and cache_key in audio_cache:
            return audio_cache[cache_key]
        
        # Prepare the request to Azure's TTS service
        headers = {
            "Content-Type": "application/json",
            "api-key": tts_api_key
        }
        
        payload = {
            "model": tts_model,
            "input": request.text,
            "voice": request.voice
        }
        
        # Make the request to Azure
        response = requests.post(
            f"{tts_endpoint}?api-version={tts_api_version}",
            headers=headers,
            json=payload
        )
        
        if response.status_code != 200:
            print(f"TTS API Error: {response.status_code} - {response.text}")
            return JSONResponse(
                status_code=response.status_code,
                content={"error": f"TTS API Error: {response.text}"}
            )
        
        # Get the audio data and encode as base64
        audio_data_base64 = base64.b64encode(response.content).decode('utf-8')
        
        result = {
            "success": True,
            "audioData": audio_data_base64,
            "contentType": response.headers.get("Content-Type", "audio/mpeg")
        }
        
        # Store in cache if cache_key is provided
        if cache_key:
            audio_cache[cache_key] = result
        
        return result
    
    except Exception as e:
        print(f"Error in text_to_speech: {str(e)}")
        return JSONResponse(
            status_code=500,
            content={"error": f"TTS error: {str(e)}"}
        )

@app.get("/api/get-audio/{cache_key}")
async def get_audio(cache_key: str):
    """
    Get cached audio by key
    """
    if cache_key not in audio_cache:
        raise HTTPException(status_code=404, detail="Audio not found")
    
    return audio_cache[cache_key]

if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=5000, reload=True)