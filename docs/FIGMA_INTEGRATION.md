# Figma Integration Guide

## Overview

The GenAI QA Multi-Agent System now supports **automatic test case generation directly from Figma designs**! You can generate test cases in three ways:

1. **Requirements Only** - Upload requirement files or enter text
2. **Requirements + Figma** - Combine requirements with Figma design context for enhanced test cases
3. **Figma Only** - Generate test cases directly from Figma design (NEW!)

## Setup

### 1. Get a Figma Access Token

1. Go to https://www.figma.com/developers/api#access-tokens
2. Log in to your Figma account
3. Click "Get personal access token"
4. Copy the token

### 2. Configure the Token

Add your Figma access token to the `.env` file:

```bash
FIGMA_ACCESS_TOKEN="your-figma-token-here"
```

### 3. Restart Services

Restart the services to pick up the new environment variable:

```bash
# Kill existing processes
pkill -f "uvicorn.*8001"
pkill -f "uvicorn.*8004"
pkill -f "streamlit"

# Start services
python3 -m uvicorn agents.req2testcase_agent.main:app --port 8001 --reload &
python3 -m uvicorn testcase_mcp_server.main:app --port 8004 --reload &
streamlit run frontend/app.py --server.port 8501
```

## Usage

### Option 1: Figma Only Mode (No Requirements Needed!)

1. Open http://localhost:8501
2. Go to **📝 Requirements → Manual Tests** tab
3. **Leave file upload and text area empty**
4. Paste your Figma link in the "Figma Design Link" field:
   ```
   https://www.figma.com/design/ABC123/My-Design?node-id=0-1
   ```
5. Set "Test cases per requirement" (e.g., 2)
6. Click **"Generate Manual Test Cases"**

The system will:
- Extract the file key from your Figma URL
- Fetch the design data using Figma API
- Identify screens, frames, and components
- Extract UI elements (buttons, inputs, labels, messages)
- Generate requirements automatically
- Create test cases for each screen

### Option 2: Requirements + Figma (Enhanced Mode)

1. Upload requirement files OR enter requirement text
2. Add your Figma link
3. Generate test cases

The system will enhance test cases with design-specific steps like:
- "Verify the button color matches the Figma design"
- "Check spacing between elements aligns with design specs"
- "Confirm hover effects match the Figma link"

### Option 3: Requirements Only (Original Mode)

1. Upload requirement files OR enter requirement text
2. Leave Figma link empty
3. Generate test cases

## What Gets Extracted from Figma

The Figma integration extracts:

### 1. File Metadata
- File name
- Overall design context

### 2. Screens/Frames
- Screen names (e.g., "Login Page", "Dashboard")
- Frame types (FRAME, COMPONENT, COMPONENT_SET)

### 3. UI Elements
- **Buttons**: Submit, Login, Cancel, Save, etc.
- **Input Fields**: Username, Password, Email, etc.
- **Labels**: Text labels and headings
- **Messages**: Error messages, success notifications

### 4. Generated Requirements

Example output from Figma:
```
Design File: My App Design - The application should implement the design specifications from the Figma file.

Screen: Login Page | Buttons: Login Button, Sign Up | Input fields: Username Input, Password Input

Screen: Dashboard | Buttons: Logout, Settings | Labels: Welcome Message, User Stats
```

## Example Test Cases Generated

### From Figma Only:

**Screen: Login Page**
- TC1: Verify Login Page Layout
  - Steps include checking button placement, input field styling, color scheme
- TC2: Validate Login Form Elements
  - Steps include verifying all UI components exist and match design

### From Requirements + Figma:

**REQ-001: User Login**
- TC1: Verify Login Functionality
  - Steps include functional testing PLUS design verification
  - "Verify button color matches Figma design"
  - "Check spacing aligns with design specifications"

## Supported Figma URL Formats

- `https://www.figma.com/file/ABC123/My-Design`
- `https://www.figma.com/design/ABC123/My-Design?node-id=0-1`
- `https://www.figma.com/file/ABC123/My-Design?node-id=1-2&t=xyz`

## Troubleshooting

### "Could not extract file key from URL"
- Check that your Figma URL is in the correct format
- Make sure it contains `/file/` or `/design/` followed by the file key

### "Figma access token is required"
- Verify `FIGMA_ACCESS_TOKEN` is set in `.env`
- Restart services after adding the token

### "403 Forbidden" or "404 Not Found"
- Check that your Figma token has access to the file
- Verify the file exists and you have permission to view it
- Make sure the file is not private/restricted

### No requirements extracted from Figma
- Check that your Figma file has screens/frames with text content
- Verify the design has named components
- Try adding more descriptive names to your Figma layers

## API Reference

### FigmaClient

```python
from mcp_core.figma_client import FigmaClient

client = FigmaClient(access_token="your-token")

# Extract file key from URL
file_key = client.extract_file_key("https://www.figma.com/file/ABC123/...")

# Get file data
file_data = client.get_file(file_key, depth=3)

# Extract requirements
requirements = client.extract_requirements_from_file(figma_url)
```

## Future Enhancements

Planned improvements:
- [ ] Extract user flows from Figma prototypes
- [ ] Identify interactive elements (hover states, animations)
- [ ] Parse design tokens (colors, typography, spacing)
- [ ] Support Figma plugins for enhanced metadata
- [ ] Generate visual regression test cases

