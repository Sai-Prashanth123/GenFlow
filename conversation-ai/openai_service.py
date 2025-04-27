import os
import logging
from typing import List, Dict, Any, Optional
from openai import AzureOpenAI
from dotenv import load_dotenv

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

class OpenAIService:
    """Service for OpenAI API interactions."""
    
    def __init__(self, client=None, deployment=None, model=None):
        """
        Initialize the OpenAI service.
        
        Args:
            client: The Azure OpenAI client instance
            deployment: The deployment name for Azure OpenAI
            model: The model name to use
        """
        self.knowledge_base = ""
        self.model = model or "gpt-4o"
        self.deployment = deployment or "gpt-4o"
        self.context_window = []  # Store conversation history
        self.max_context_length = 10  # Maximum number of messages to keep
        
        # Use provided client or create a default one from env variables
        if client:
            self.client = client
        else:
            logger.warning("No Azure OpenAI client provided, attempting to create one from environment variables.")
            try:
                self.client = AzureOpenAI(
                    api_version=os.getenv("AZURE_API_VERSION", "2024-02-15-preview"),
                    azure_endpoint=os.getenv("AZURE_ENDPOINT"),
                    api_key=os.getenv("AZURE_API_KEY"),
                )
            except Exception as e:
                logger.error(f"Failed to initialize Azure OpenAI client: {e}")
                self.client = None
    
    def set_knowledge_base(self, text: str) -> None:
        """
        Set the knowledge base from extracted text.
        
        Args:
            text: The extracted text to use as knowledge base
        """
        self.knowledge_base = text
        logger.info(f"Knowledge base set with {len(text)} characters")
    
    def get_knowledge_base_summary(self) -> str:
        """
        Generate a summary of the knowledge base.
        
        Returns:
            A summary of the knowledge base content
        """
        if not self.knowledge_base:
            return "No knowledge base has been set."
            
        if not self.client:
            return "Azure OpenAI client is not initialized."
            
        try:
            response = self.client.chat.completions.create(
                model=self.deployment,
                messages=[
                    {"role": "system", "content": "You are a helpful assistant who summarizes documents."},
                    {"role": "user", "content": f"Please provide a concise summary of the following text. Focus on the main topics and key information:\n\n{self.knowledge_base[:4000]}..."}
                ]
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"Error generating summary: {str(e)}")
            return "Unable to generate summary due to an error."
    
    async def get_response(self, user_message: str) -> Dict[str, Any]:
        """
        Get a response from the AI based on the knowledge base and conversation history.
        
        Args:
            user_message: The user's message
            
        Returns:
            Dict containing the AI response and other metadata
        """
        if not self.knowledge_base:
            return {
                "response": "I don't have any knowledge base to work with. Please upload a document first.",
                "source": "system"
            }
            
        if not self.client:
            return {
                "response": "Azure OpenAI client is not initialized. Please check your configuration.",
                "source": "error"
            }
            
        # Add user message to context window
        self.context_window.append({"role": "user", "content": user_message})
        
        # Limit context window size
        if len(self.context_window) > self.max_context_length:
            self.context_window = self.context_window[-self.max_context_length:]
        
        try:
            # Create messages with system instruction, knowledge base, and conversation history
            messages = [
                {
                    "role": "system", 
                    "content": f"""You are an AI tutor who helps users learn EXCLUSIVELY from the content of their uploaded document.

Follow these EXTREMELY IMPORTANT RULES while responding:
	1.	Analyze if the user’s topic/question is covered in the document.
	2.	If covered, respond ONLY with the document’s content.
	3.	If not covered, clearly mention: “Content not present, I’m taking it from outsource” — then provide accurate, related content from outsource.
	4.	If content is present, DO NOT use general knowledge. Only if content is not present, then use outside knowledge.
	5.	Maintain a CONSISTENT stance throughout the conversation.
	6.	If the user asks for clarification, only elaborate related to the original topic.
	7.	Be conversational and natural in tone.
	8.	NEVER say phrases like “Based on the document…” — just answer smoothly.
	9.	Always create a linkage to previous questions to maintain flow and coherence.
	10.	Always follow these steps for every single response.
IMPORTANT: If you're unsure whether the information is in the document, err on the side of saying it's not. Never risk providing information that's not in the document.

DOCUMENT CONTENT:
{self.knowledge_base[:5000]}...
"""
                }
            ]
            
            # Add conversation history
            messages.extend(self.context_window)
            
            # Get response from Azure OpenAI
            response = self.client.chat.completions.create(
                model=self.deployment,
                messages=messages,
                temperature=0.3,  # Lower temperature for more consistent responses
                max_tokens=1000
            )
            
            # Extract response text
            ai_response = response.choices[0].message.content
            
            # Add AI response to context window
            self.context_window.append({"role": "assistant", "content": ai_response})
            
            return {
                "response": ai_response,
                "source": "knowledge_base",
                "model": self.model
            }
        except Exception as e:
            logger.error(f"Error getting AI response: {str(e)}")
            return {
                "response": f"I encountered an error while processing your request. Please try again later.",
                "source": "error",
                "error": str(e)
            } 