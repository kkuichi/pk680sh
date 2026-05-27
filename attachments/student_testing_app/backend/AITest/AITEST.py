import os
from openai import OpenAI

client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

prompt = input("Zadaj prompt: ")

response = client.responses.create(
    model="gpt-5.4",
    input=prompt
)

print("\n--- ODPOVEĎ MODELU ---")
print(response.output_text)