from openai import OpenAI

client = OpenAI(api_key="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")

response = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[
        {"role": "user", "content": "Hello!"}
    ]
)

print(response.choices[0].message["content"])

