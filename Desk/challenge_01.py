
import os
import sys
import time
import argparse

from dotenv import load_dotenv
from openai import (
    OpenAI,
    RateLimitError,
    APITimeoutError,
    APIConnectionError,
    APIStatusError,
)

# Load environment variables
load_dotenv()

ENDPOINT = os.getenv("FOUNDRY_RESOURCE_ENDPOINT")
API_KEY = os.getenv("FOUNDRY_API_KEY")
DEFAULT_MODEL = os.getenv("GPT_DEPLOYMENT")

INPUT_COST_PER_1M = float(os.getenv("INPUT_COST_PER_1M", "0"))
OUTPUT_COST_PER_1M = float(os.getenv("OUTPUT_COST_PER_1M", "0"))

# Desk system prompt
SYSTEM_PROMPT = """
You are Desk, an AI assistant for a manufacturing and industrial
supply company.

Your job is to help employees and customers with questions about
products, orders, pricing, shipping, returns and company policies.

Use only information provided to you.
Do not invent product details, prices, order information or company
policies.

If you do not know the answer, clearly say that you do not know.
Keep your answers clear, helpful and concise.
"""


class SimulatedRateLimit(Exception):
    """Used to test retry behaviour without calling the API."""
    pass


def calculate_cost(input_tokens, output_tokens):
    input_cost = (input_tokens / 1_000_000) * INPUT_COST_PER_1M
    output_cost = (output_tokens / 1_000_000) * OUTPUT_COST_PER_1M
    return input_cost + output_cost


def ask_desk(question, model, simulate_429=False):

    if not ENDPOINT or not API_KEY or not DEFAULT_MODEL:
        raise ValueError(
            "Missing configuration. Check FOUNDRY_RESOURCE_ENDPOINT, "
            "FOUNDRY_API_KEY and GPT_DEPLOYMENT in your .env file."
        )

    client = OpenAI(
        base_url=f"{ENDPOINT.rstrip('/')}/openai/v1/",
        api_key=API_KEY,
        timeout=20.0,
        max_retries=0
    )

    max_attempts = 3

    for attempt in range(1, max_attempts + 1):

        try:
            print(f"\nSending request to Desk... (Attempt {attempt})")

            # Simulate a rate-limit error for testing
            if simulate_429:
                raise SimulatedRateLimit("Simulated HTTP 429 error")

            start_time = time.perf_counter()

            response = client.responses.create(
                model=model,
                instructions=SYSTEM_PROMPT,
                input=question
            )

            latency = time.perf_counter() - start_time

            answer = response.output_text

            input_tokens = response.usage.input_tokens
            output_tokens = response.usage.output_tokens

            estimated_cost = calculate_cost(
                input_tokens,
                output_tokens
            )

            print("\nDesk:")
            print(answer)

            print("\n" + "-" * 45)
            print("USAGE SUMMARY")
            print("-" * 45)

            print(f"Input tokens  : {input_tokens}")
            print(f"Output tokens : {output_tokens}")
            print(f"Latency       : {latency:.2f} seconds")

            if INPUT_COST_PER_1M == 0 and OUTPUT_COST_PER_1M == 0:
                print("Estimated cost: Not configured")
            else:
                print(f"Estimated cost: ${estimated_cost:.6f}")

            print("-" * 45)

            return

        except (
            RateLimitError,
            APITimeoutError,
            APIConnectionError,
            SimulatedRateLimit
        ) as error:

            print(f"\nTemporary error: {error}")

        except APIStatusError as error:

            # Retry only server-side errors
            if error.status_code < 500:
                raise

            print(f"\nServer error: {error.status_code}")

        except Exception as error:
            raise RuntimeError(f"Request failed: {error}") from error

        if attempt < max_attempts:
            wait_time = 2 ** (attempt - 1)

            print(f"Retrying in {wait_time} seconds...")
            time.sleep(wait_time)

    raise RuntimeError(
        f"Request failed after {max_attempts} attempts. "
        "Please check your network, API endpoint and deployment."
    )


def main():

    parser = argparse.ArgumentParser(
        description="Desk - Ask your AI assistant"
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True
    )

    ask_parser = subparsers.add_parser(
        "ask",
        help="Ask Desk a question"
    )

    ask_parser.add_argument(
        "question",
        help="Your question"
    )

    ask_parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help="Model deployment name"
    )

    ask_parser.add_argument(
        "--temperature",
        type=float,
        default=0.2,
        help="Response creativity (0 to 1)"
    )

    ask_parser.add_argument(
        "--simulate-429",
        action="store_true",
        help="Simulate a rate-limit error to test retries"
    )

    args = parser.parse_args()


    try:
        ask_desk(
            question=args.question,
            model=args.model,
            simulate_429=args.simulate_429
        )

    except Exception as error:
        print(f"\nDesk failed: {error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
