import PyPDF2
import io
import logging
from typing import Optional, Dict, Any

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class PDFProcessor:
    """Handles extraction of text from PDF files."""
    
    @staticmethod
    async def extract_text(file_bytes: bytes) -> Dict[str, Any]:
        """
        Extract text from a PDF file.
        
        Args:
            file_bytes: The PDF file as bytes
            
        Returns:
            Dict containing the extracted text and metadata
        """
        try:
            # Create a BytesIO object from the file bytes
            pdf_file = io.BytesIO(file_bytes)
            
            # Create a PDF reader object
            pdf_reader = PyPDF2.PdfReader(pdf_file)
            
            # Get total number of pages
            num_pages = len(pdf_reader.pages)
            logger.info(f"Processing PDF with {num_pages} pages")
            
            # Extract text from each page
            full_text = ""
            for page_num in range(num_pages):
                page = pdf_reader.pages[page_num]
                page_text = page.extract_text()
                if page_text:
                    full_text += page_text + "\n\n"
            
            # Get PDF metadata
            metadata = {}
            if pdf_reader.metadata:
                for key, value in pdf_reader.metadata.items():
                    if key.startswith('/'):
                        clean_key = key[1:]  # Remove leading slash
                        metadata[clean_key] = value
            
            logger.info(f"Successfully extracted {len(full_text)} characters from PDF")
            
            return {
                "text": full_text,
                "num_pages": num_pages,
                "metadata": metadata
            }
        except Exception as e:
            logger.error(f"Error extracting text from PDF: {str(e)}")
            raise Exception(f"Failed to extract text from PDF: {str(e)}") 