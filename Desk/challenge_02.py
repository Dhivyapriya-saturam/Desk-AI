
import os
import json
import re
import time
from pathlib import Path

import tiktoken
from dotenv import load_dotenv
from openai import OpenAI
from pathlib import Path
import json

from read_email import process_emails


# --------------------------------------------------
# 1. Load environment variables
# --------------------------------------------------

load_dotenv()

endpoint = os.getenv("FOUNDRY_RESOURCE_ENDPOINT")
api_key = os.getenv("FOUNDRY_API_KEY")
deployment_name = os.getenv("GPT_DEPLOYMENT")

if not endpoint or not api_key or not deployment_name:
    raise ValueError("Please check your .env configuration.")


# --------------------------------------------------
# 2. Initialize GPT client
# --------------------------------------------------

client = OpenAI(
    base_url=f"{endpoint.rstrip('/')}/openai/v1/",
    api_key=api_key,
    timeout=30.0,
    max_retries=2
)


# --------------------------------------------------
# 3. System instructions
# --------------------------------------------------

system_prompt = """
You are Desk, an AI assistant for a manufacturing
and industrial supply company.

Your role:
- Help users with products, orders, pricing and policies.
- Provide accurate and useful information.
- Understand follow-up questions using conversation history.

Your tone:
- Professional, friendly and concise.
- Use simple language.

Important rules:
- Use only the information available in the conversation.
- Never invent product details, prices, order information
  or company policies.
- If you don't know the answer, clearly say so.
"""


# --------------------------------------------------
# 4. Conversation configuration
# --------------------------------------------------

messages = []

session_folder = Path("sessions")
session_folder.mkdir(exist_ok=True)

TOKEN_LIMIT = 6000

# Token counter
try:
    encoding = tiktoken.encoding_for_model("gpt-4o")
except KeyError:
    encoding = tiktoken.get_encoding("cl100k_base")


# Running usage totals
total_input_tokens = 0
total_output_tokens = 0


# --------------------------------------------------
# 5. Estimate conversation tokens
# --------------------------------------------------

def estimate_tokens(conversation):

    total = 0

    # Include system instructions in the estimate
    total += len(encoding.encode(system_prompt))

    for message in conversation:

        total += len(
            encoding.encode(message["content"])
        )

        # Approximate overhead for message structure
        total += 4

    return total


# --------------------------------------------------
# 6. Sliding window
# --------------------------------------------------

def trim_history():

    global messages

    while estimate_tokens(messages) > TOKEN_LIMIT:

        if len(messages) <= 1:
            print("Warning: A single message exceeds the token limit.")
            break

        # Keep the first user message pinned.
        # Remove the oldest subsequent user/assistant turn.
        if messages[0]["role"] == "user":
            pinned_message = messages[0]
            remaining = messages[1:]

            if not remaining:
                break

            # Remove the oldest complete turn
            if remaining[0]["role"] == "user":
                del messages[0:1]
            else:
                del messages[1:2]

            # Keep the original first user message
            if pinned_message not in messages:
                messages.insert(0, pinned_message)

        else:
            # Fallback: remove the oldest message
            messages.pop(0)

    print(
        f"\nConversation tokens (estimated): "
        f"{estimate_tokens(messages)} / {TOKEN_LIMIT}"
    )


# --------------------------------------------------
# 7. Save conversation
# --------------------------------------------------

def save_session(name):

    safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", name)

    if not safe_name:
        print("Please provide a valid session name.")
        return

    file_path = session_folder / f"{safe_name}.json"

    session_data = {
        "messages": messages,
        "total_input_tokens": total_input_tokens,
        "total_output_tokens": total_output_tokens
    }

    with open(file_path, "w", encoding="utf-8") as file:
        json.dump(session_data, file, indent=4)

    print(f"Session saved: {file_path}")


# --------------------------------------------------
# 8. Load conversation
# --------------------------------------------------

def load_session(name):

    global messages
    global total_input_tokens
    global total_output_tokens

    safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", name)

    if not safe_name:
        print("Please provide a valid session name.")
        return

    file_path = session_folder / f"{safe_name}.json"

    if not file_path.exists():
        print("Session not found.")
        return

    with open(file_path, "r", encoding="utf-8") as file:
        session_data = json.load(file)

    messages = session_data.get("messages", [])
    total_input_tokens = session_data.get("total_input_tokens", 0)
    total_output_tokens = session_data.get("total_output_tokens", 0)

    print(f"Session loaded: {safe_name}")
    print(f"Messages restored: {len(messages)}")


# --------------------------------------------------
# 9. Reset conversation
# --------------------------------------------------

def reset_session():

    global messages
    global total_input_tokens
    global total_output_tokens

    messages = []

    total_input_tokens = 0
    total_output_tokens = 0

    print("Conversation history has been reset.")


# --------------------------------------------------
# 10. Send message with streaming
# --------------------------------------------------

def chat(user_input):

    global messages
    global total_input_tokens
    global total_output_tokens

    messages.append({
        "role": "user",
        "content": user_input
    })

    # Trim older turns before sending
    trim_history()

    print("\nDesk: ", end="", flush=True)

    assistant_response = ""

    input_tokens = 0
    output_tokens = 0

    start_time = time.perf_counter()

    try:

        stream = client.responses.create(
            model=deployment_name,
            instructions=system_prompt,
            input=messages,
            stream=True
        )

        for event in stream:

            if event.type == "response.output_text.delta":

                print(event.delta, end="", flush=True)
                assistant_response += event.delta

            elif event.type == "response.completed":

                usage = event.response.usage

                if usage:
                    input_tokens = usage.input_tokens
                    output_tokens = usage.output_tokens

        latency = time.perf_counter() - start_time

        print("\n")

        if not assistant_response:
            print("No response received.")
            messages.pop()
            return

        # Store assistant response
        messages.append({
            "role": "assistant",
            "content": assistant_response
        })

        # Update running totals
        total_input_tokens += input_tokens
        total_output_tokens += output_tokens

        print("-" * 45)
        print("TOKEN USAGE")
        print("-" * 45)

        print(f"Input tokens this turn : {input_tokens}")
        print(f"Output tokens this turn: {output_tokens}")

        print(f"\nTotal input tokens    : {total_input_tokens}")
        print(f"Total output tokens   : {total_output_tokens}")

        print(f"Latency               : {latency:.2f} seconds")
        print("-" * 45)

    except Exception as error:

        # Remove the unanswered user message
        if messages and messages[-1]["role"] == "user":
            messages.pop()

        print(f"\nRequest failed: {error}")


# --------------------------------------------------
# 11. Main conversation loop
# --------------------------------------------------

def main():

    print("=" * 45)
    print("       DESK - MANUFACTURING AI")
    print("=" * 45)

    print("\nCommands:")
    print("/reset       - Reset conversation")
    print("/save name   - Save conversation")
    print("/load name   - Load conversation")
    print("/exit        - Exit Desk")

    print("\nStart chatting with Desk!\n")

    while True:

        user_input = input("\nYou: ").strip()

        if not user_input:
            continue

        if user_input.lower() in ["/exit", "exit"]:
            print("Conversation ended.")
            break

        elif user_input.lower() == "/reset":
            reset_session()

        elif user_input.startswith("/save "):
            name = user_input[6:].strip()
            save_session(name)

        elif user_input.startswith("/load "):
            name = user_input[6:].strip()
            load_session(name)

        elif user_input.lower() == "/save":
            print("Usage: /save session_name")

        elif user_input.lower() == "/load":
            print("Usage: /load session_name")

        elif user_input.lower() == "/emails":
            process_emails(client, deployment_name, system_prompt)

        else:
            chat(user_input)

if __name__ == "__main__":
    main()

