"""AAI-0002-W1-02: Supervisor Q&A agent with tool selection"""

# AI calls use YOUR free Gemini key: click "AI key" in the toolbar once to connect it.
# Never paste the key into this file.
from assistant.agent import answer


def main() -> None:
    sample_questions = [
        "What is the tank temperature and status at centre KC-07?",
        "Which centres currently have active alerts?",
        "What is the weather forecast in Bengaluru tomorrow?",
    ]
    for question in sample_questions:
        print(f"Q: {question}")
        print(f"A: {answer(question)}\n")


if __name__ == "__main__":
    main()

