import os
from openai import OpenAI
from dotenv import load_dotenv
 
# ----------------------------------------
# 🔐 Load Environment Variables
# ----------------------------------------
load_dotenv()

client = OpenAI(
    api_key = os.getenv("OPENAI_API_KEY")
)

response = client.responses.create(
    model="gpt-4o",
    instructions="You are an assistant that give answers to the input",
    input="What is open AI?",
)

print(response.output_text)
#print(response.output[0].content[0].text)