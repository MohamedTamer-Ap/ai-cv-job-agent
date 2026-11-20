
from app.openai_client import client

response = client.responses.create(
    model="gpt-6-astra",
    input="Explain what a Python function is in one simple sentence."
)

print("\n===== OPENAI RESPONSE =====")
print(response.output_text)
