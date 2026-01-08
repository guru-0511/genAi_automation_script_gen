"""
Figma API client for fetching design data.
Extracts screens, components, and text content from Figma files.
"""
import os
import re
import requests
from typing import Dict, List, Any, Optional
from urllib.parse import urlparse, parse_qs


class FigmaClient:
    """Client for interacting with Figma REST API."""
    
    def __init__(self, access_token: Optional[str] = None):
        """
        Initialize Figma client.
        
        Args:
            access_token: Figma personal access token. If not provided, reads from FIGMA_ACCESS_TOKEN env var.
        """
        self.access_token = access_token or os.getenv("FIGMA_ACCESS_TOKEN")
        self.base_url = "https://api.figma.com/v1"
        
    def _get_headers(self) -> Dict[str, str]:
        """Get headers for Figma API requests."""
        if not self.access_token:
            raise ValueError("Figma access token is required. Set FIGMA_ACCESS_TOKEN environment variable.")
        return {
            "X-Figma-Token": self.access_token,
            "Content-Type": "application/json"
        }
    
    def extract_file_key(self, figma_url: str) -> Optional[str]:
        """
        Extract file key from Figma URL.
        
        Examples:
            https://www.figma.com/file/ABC123/My-Design -> ABC123
            https://www.figma.com/design/ABC123/My-Design?node-id=0-1 -> ABC123
        """
        # Pattern: /file/{key}/ or /design/{key}/
        match = re.search(r'/(?:file|design)/([a-zA-Z0-9]+)', figma_url)
        if match:
            return match.group(1)
        return None
    
    def get_file(self, file_key: str, depth: Optional[int] = None) -> Dict[str, Any]:
        """
        Get Figma file data.
        
        Args:
            file_key: Figma file key
            depth: How deep to traverse the document tree (optional)
            
        Returns:
            File data including document tree, components, styles
        """
        url = f"{self.base_url}/files/{file_key}"
        params = {}
        if depth is not None:
            params["depth"] = depth
            
        response = requests.get(url, headers=self._get_headers(), params=params)
        response.raise_for_status()
        return response.json()
    
    def extract_text_from_node(self, node: Dict[str, Any]) -> List[str]:
        """
        Recursively extract all text content from a node and its children.
        
        Args:
            node: Figma node object
            
        Returns:
            List of text strings found in the node tree
        """
        texts = []
        
        # Get text from TEXT nodes
        if node.get("type") == "TEXT" and node.get("characters"):
            texts.append(node["characters"])
        
        # Get node name (often contains meaningful labels)
        if node.get("name"):
            texts.append(node["name"])
        
        # Recursively process children
        for child in node.get("children", []):
            texts.extend(self.extract_text_from_node(child))
        
        return texts
    
    def extract_screens(self, document: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Extract screen/frame information from document.
        
        Args:
            document: Figma document node
            
        Returns:
            List of screen objects with name and text content
        """
        screens = []
        
        # Iterate through canvas nodes (pages)
        for canvas in document.get("children", []):
            if canvas.get("type") != "CANVAS":
                continue
                
            # Get top-level frames (screens)
            for frame in canvas.get("children", []):
                if frame.get("type") in ["FRAME", "COMPONENT", "COMPONENT_SET"]:
                    screen_name = frame.get("name", "Unnamed Screen")
                    texts = self.extract_text_from_node(frame)
                    
                    screens.append({
                        "id": frame.get("id"),
                        "name": screen_name,
                        "type": frame.get("type"),
                        "texts": texts
                    })
        
        return screens
    
    def _identify_ui_elements(self, texts: List[str]) -> Dict[str, List[str]]:
        """Categorize UI elements from text content."""
        buttons = []
        inputs = []
        labels = []
        messages = []

        for text in texts:
            text_lower = text.lower()
            # Identify buttons
            if any(keyword in text_lower for keyword in ['button', 'btn', 'submit', 'login', 'sign in', 'sign up', 'register', 'cancel', 'save', 'delete', 'edit']):
                buttons.append(text)
            # Identify input fields
            elif any(keyword in text_lower for keyword in ['input', 'field', 'username', 'password', 'email', 'phone', 'address', 'name']):
                inputs.append(text)
            # Identify error/success messages
            elif any(keyword in text_lower for keyword in ['error', 'success', 'warning', 'message', 'alert', 'notification']):
                messages.append(text)
            # Everything else is a label
            else:
                labels.append(text)

        return {
            "buttons": buttons,
            "inputs": inputs,
            "labels": labels,
            "messages": messages
        }

    def extract_requirements_from_file(self, figma_url: str) -> List[str]:
        """
        Extract requirements from a Figma file.

        Args:
            figma_url: Figma file URL

        Returns:
            List of requirement strings extracted from the design
        """
        file_key = self.extract_file_key(figma_url)
        if not file_key:
            raise ValueError(f"Could not extract file key from URL: {figma_url}")

        # Get file data (depth=3 to get pages, frames, and some children)
        file_data = self.get_file(file_key, depth=3)
        document = file_data.get("document", {})
        file_name = file_data.get("name", "Figma Design")

        # Extract screens
        screens = self.extract_screens(document)

        # Generate requirements from screens
        requirements = []

        # Add overall file requirement
        requirements.append(f"Design File: {file_name} - The application should implement the design specifications from the Figma file.")

        for screen in screens:
            screen_name = screen["name"]
            texts = screen["texts"]

            if not texts:
                # Screen with no text - just mention it exists
                requirements.append(f"Screen: {screen_name} - The application should display the {screen_name} screen with the designed layout and visual elements.")
                continue

            # Categorize UI elements
            unique_texts = list(dict.fromkeys(texts))
            ui_elements = self._identify_ui_elements(unique_texts)

            # Create detailed requirement for the screen
            req_parts = [f"Screen: {screen_name}"]

            if ui_elements["buttons"]:
                req_parts.append(f"Buttons: {', '.join(ui_elements['buttons'][:3])}")
            if ui_elements["inputs"]:
                req_parts.append(f"Input fields: {', '.join(ui_elements['inputs'][:3])}")
            if ui_elements["messages"]:
                req_parts.append(f"Messages: {', '.join(ui_elements['messages'][:2])}")

            requirements.append(" | ".join(req_parts))

        return requirements

