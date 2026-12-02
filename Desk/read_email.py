import json
from pathlib import Path

# Emails live in challenges/seed/emails
EMAIL_FOLDER = Path(__file__).resolve().parents[1] / "seed" / "emails"

def read_emails(limit=5):

    email_files = sorted(EMAIL_FOLDER.glob("*.txt"))[:limit]

    if not email_files:
        print("No .txt email files found in the emails folder.")
        return []

    emails = []

    for email_file in email_files:

        content = email_file.read_text(encoding="utf-8")

        emails.append({
            "email_id": email_file.stem,
            "content": content
        })

    return emails

def process_emails(client, deployment_name, system_prompt):
    """client, deployment_name and system_prompt are passed in from
    challenge_02.py, so this file doesn't import challenge_02 (no circular import)."""

    emails = read_emails(limit=5)

    if not emails:
        return

    email_text = ""

    for email in emails:
        email_text += (
            f"\n\nEmail ID: {email['email_id']}\n"
            f"{email['content']}\n"
        )

    prompt = f"""
    Extract information from these customer emails.

    For each email, identify:
    - email_id
    - sender
    - subject
    - order_id
    - request_type
    - requested_information
    - sku
    - quantity

    Rules:
    - Extract only information present in the email.
    - Use null for missing values.
    - Do not invent order statuses, SKUs or quantities.
    - Return only a valid JSON array.
    - Do not use Markdown code fences.

    Customer emails:
    {email_text}
    """

    print("\nDesk is processing the customer emails...\n")

    response = client.responses.create(
        model=deployment_name,
        instructions=system_prompt,
        input=prompt
    )

    result = response.output_text

    print("Desk response:")
    print(result)

    # Try loading the response into Python
    try:
        extracted_data = json.loads(result)

        print("\nSuccessfully loaded JSON into Python!")
        print(f"Number of extracted records: {len(extracted_data)}")

        for item in extracted_data:
            print(item)

        # Save extracted data
        output_file = Path(__file__).parent / "extracted_emails.json"

        with open(output_file, "w", encoding="utf-8") as file:
            json.dump(extracted_data, file, indent=4)

        print(f"\nResults saved to: {output_file}")

    except json.JSONDecodeError as error:
        print("\nCould not load the response as JSON.")
        print(f"JSON error: {error}")
        print("Check the model response and try again.")