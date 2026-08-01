from transformers import pipeline

# Initialize the text-generation pipeline with a Gemma model
generator = pipeline(
    task="text-generation", 
    model="google/gemma-2-2b-it", # Or use your preferred Gemma model ID
    device_map="auto"
)

# Run a prompt through the pipeline
outputs = generator(
    "Explain gravity in one simple sentence:", 
    max_new_tokens=50,
    return_full_text=False
)

print(outputs[0]["generated_text"])
