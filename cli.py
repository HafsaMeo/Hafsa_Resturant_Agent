"""Terminal chat: python cli.py"""
from dotenv import load_dotenv
from pydantic_ai.exceptions import AgentRunError

from app.agent import Chat


def main() -> None:
    load_dotenv()
    try:
        chat = Chat()
    except Exception as e:  # missing key or database not reachable
        raise SystemExit(f"Could not start: {e}")
    print("Hafsa Restaurant assistant ready. Type 'exit' to quit.\n")
    while True:
        try:
            text = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text.lower() in {"exit", "quit"}:
            break
        if not text:
            continue
        try:
            print(f"\nHafsa Restaurant: {chat.send(text)}\n")
        except AgentRunError as e:
            print(f"\n[The AI service failed: {e}]\nPlease try again in a minute.\n")


if __name__ == "__main__":
    main()
