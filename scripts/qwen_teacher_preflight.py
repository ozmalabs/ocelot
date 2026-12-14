"""Exercise both Arcangel evidence schemas without writing a learner checkpoint."""
from math import ceil
from time import monotonic

from domains.openai_teacher import ShadowInterpretationQuestion, TeacherQuestion
from domains.qwen_teacher import MODEL, QwenTeacher


def main():
    teacher = QwenTeacher()
    teacher.verify_model()
    durations = []
    for trial in range(5):
        context = {"ordered_tiles": ["red", "blue"], "trial": trial}
        requests = (
            (teacher.ask, TeacherQuestion(
                "Which tile comes first?", {"first": "blue"}, context,
            )),
            (teacher.interpret, ShadowInterpretationQuestion(
                "Which tile comes first?", {"speech_act": "statement"}, context,
            )),
        )
        for query, question in requests:
            start = monotonic()
            lesson = query(question)
            durations.append(monotonic() - start)
            print(f"{query.__name__} {trial + 1}/5 {lesson.verdict}", flush=True)
    p95 = sorted(durations)[ceil(0.95 * len(durations)) - 1]
    print(f"{MODEL} validated {len(durations)}/10 replies, p95 {p95:.2f}s")


if __name__ == "__main__":
    main()
