from __future__ import annotations

import re
import urllib.parse
from collections import Counter
from dataclasses import dataclass
from typing import Iterable


STOPWORDS = {
    "a",
    "about",
    "above",
    "after",
    "again",
    "against",
    "all",
    "also",
    "am",
    "an",
    "and",
    "any",
    "are",
    "as",
    "at",
    "be",
    "because",
    "been",
    "before",
    "being",
    "below",
    "between",
    "both",
    "but",
    "by",
    "can",
    "could",
    "did",
    "do",
    "does",
    "doing",
    "down",
    "during",
    "each",
    "few",
    "for",
    "from",
    "further",
    "had",
    "has",
    "have",
    "having",
    "he",
    "her",
    "here",
    "hers",
    "herself",
    "him",
    "himself",
    "his",
    "how",
    "i",
    "if",
    "in",
    "into",
    "is",
    "it",
    "its",
    "itself",
    "just",
    "me",
    "more",
    "most",
    "my",
    "myself",
    "no",
    "nor",
    "not",
    "now",
    "of",
    "off",
    "on",
    "once",
    "only",
    "or",
    "other",
    "our",
    "ours",
    "ourselves",
    "out",
    "over",
    "own",
    "same",
    "she",
    "should",
    "so",
    "some",
    "such",
    "than",
    "that",
    "the",
    "their",
    "theirs",
    "them",
    "themselves",
    "then",
    "there",
    "these",
    "they",
    "this",
    "those",
    "through",
    "to",
    "too",
    "under",
    "until",
    "up",
    "very",
    "was",
    "we",
    "were",
    "what",
    "when",
    "where",
    "which",
    "while",
    "who",
    "whom",
    "why",
    "will",
    "with",
    "would",
    "you",
    "your",
    "yours",
    "yourself",
    "yourselves",
}

QUESTION_VERBS = {"explain", "describe", "compare", "apply", "summarize", "why", "how", "what"}
TOPIC_EXCLUSIONS = {
    "general",
    "instructions",
    "instruction",
    "product",
    "requirements",
    "requirement",
    "evaluation",
    "focus",
    "participation",
    "rules",
    "tools",
    "technology",
    "submission",
    "guidelines",
    "deadline",
    "sharp",
    "topic",
    "solution",
    "complete",
    "application",
    "applications",
    "based",
    "name",
    "web",
    "real",
    "world",
    "applicability",
    "uniqueness",
    "innovation",
    "methodology",
    "criterion",
    "criteria",
    "must",
    "system",
    "including",
    "attached",
    "link",
    "form",
    "assigned",
    "participants",
    "individuals",
}
TOPIC_HINTS = {
    "study",
    "learning",
    "chatbot",
    "agent",
    "quiz",
    "content",
    "video",
    "videos",
    "audio",
    "image",
    "images",
    "pdf",
    "multimedia",
    "knowledge",
    "interactive",
    "summary",
    "summaries",
    "source",
    "sources",
    "resource",
    "resources",
    "assistant",
    "compressed",
    "retrieve",
    "retrieval",
    "questioning",
    "question",
    "answer",
}
TOKEN_EQUIVALENTS = {
    "assistant": "chatbot",
    "assistants": "chatbot",
    "summaries": "summary",
    "summarize": "summary",
    "summarizes": "summary",
    "resources": "resource",
    "quizzes": "quiz",
    "learner": "learning",
    "learners": "learning",
    "materials": "content",
    "sources": "source",
    "ingests": "retrieve",
    "ingest": "retrieve",
    "retrieves": "retrieve",
    "retrieving": "retrieve",
}
QUESTION_EXPANSIONS = {
    "features": {"feature", "include", "includes", "must", "should", "capability", "capabilities"},
    "main": {"core", "key", "primary"},
    "problem": {"goal", "objective", "statement"},
    "quiz": {"assessment", "question", "questions", "comprehension"},
    "chatbot": {"assistant", "questions", "follow-up", "follow"},
}
GENERIC_TOPIC_LABELS = {
    "content",
    "learning",
    "source",
    "assistant",
    "resource",
    "resources",
}


@dataclass
class QuizQuestion:
    question_id: str
    prompt: str
    answer_guide: str
    explanation: str
    keywords: list[str]

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.question_id,
            "prompt": self.prompt,
            "answerGuide": self.answer_guide,
            "explanation": self.explanation,
        }


def normalize_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def split_sentences(text: str) -> list[str]:
    raw_sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", normalize_whitespace(text))
    return [s.strip() for s in raw_sentences if len(s.strip()) > 25]


def tokenize(text: str) -> list[str]:
    return [token for token in re.findall(r"[A-Za-z][A-Za-z0-9'-]{2,}", text.lower()) if token not in STOPWORDS]


def canonicalize_token(token: str) -> str:
    token = token.lower()
    if token in TOKEN_EQUIVALENTS:
        return TOKEN_EQUIVALENTS[token]
    if token.endswith("ies") and len(token) > 4:
        token = f"{token[:-3]}y"
    elif token.endswith("es") and len(token) > 5:
        token = token[:-2]
    elif token.endswith("s") and len(token) > 4:
        token = token[:-1]
    return TOKEN_EQUIVALENTS.get(token, token)


def build_frequency(tokens: Iterable[str]) -> Counter[str]:
    counts = Counter(tokens)
    if not counts:
        return counts
    top = counts.most_common(1)[0][1]
    for key in list(counts):
        counts[key] = counts[key] / top
    return counts


def _sentence_learning_score(sentence: str) -> float:
    tokens = tokenize(sentence)
    if not tokens:
        return 0.0
    hint_hits = sum(1 for token in tokens if token in TOPIC_HINTS)
    exclusion_hits = sum(1 for token in tokens if token in TOPIC_EXCLUSIONS)
    score = (hint_hits * 2.2) - (exclusion_hits * 0.7) + (min(len(tokens), 24) / 18.0)
    if "topic" in sentence.lower() and "(" in sentence and ")" in sentence:
        score += 2.5
    return score


def summarize_text(text: str, max_sentences: int = 5) -> str:
    sentences = split_sentences(text)
    if not sentences:
        return "Not enough text could be extracted to produce a strong summary."
    if len(sentences) <= max_sentences:
        return " ".join(sentences)

    frequencies = build_frequency(tokenize(text))
    scored: list[tuple[float, int, str]] = []
    for index, sentence in enumerate(sentences):
        sentence_tokens = tokenize(sentence)
        if len(sentence_tokens) < 4:
            continue
        score = sum(frequencies.get(token, 0.0) for token in sentence_tokens)
        score += _sentence_learning_score(sentence)
        if index < 2:
            score += 0.6
        if any(char.isdigit() for char in sentence):
            score += 0.15
        score += min(len(sentence_tokens), 22) / 40.0
        scored.append((score, index, sentence))

    if not scored:
        return " ".join(sentences[:max_sentences])

    chosen = sorted(sorted(scored, reverse=True)[:max_sentences], key=lambda item: item[1])
    return " ".join(sentence for _, _, sentence in chosen)


def extract_topics(text: str, limit: int = 6) -> list[dict[str, str]]:
    tokens = [token for token in tokenize(text) if token not in TOPIC_EXCLUSIONS]
    if not tokens:
        return []

    unigrams = Counter(tokens)
    ngrams = Counter()
    for size in (2, 3):
        for index in range(len(tokens) - size + 1):
            window = tokens[index:index + size]
            if any(token in TOPIC_EXCLUSIONS for token in window):
                continue
            ngrams[" ".join(window)] += 1

    candidates: list[tuple[str, int, str]] = []
    for phrase in re.findall(r"\(([A-Za-z][A-Za-z0-9\s&/-]{8,})\)", text):
        normalized = normalize_whitespace(phrase).title()
        phrase_tokens = tokenize(normalized)
        if len(normalized.split()) >= 2 and any(token in TOPIC_HINTS for token in phrase_tokens):
            candidates.append((normalized, 8, "Explicitly named concept in the source"))

    for phrase, score in ngrams.most_common(limit * 4):
        if len(phrase) > 48 or phrase.startswith("http"):
            continue
        words = phrase.split()
        if any(word in TOPIC_EXCLUSIONS for word in words):
            continue
        if score == 1 and not any(word in TOPIC_HINTS for word in words):
            continue
        if score == 1 and max(len(word) for word in words) < 7:
            continue
        candidates.append((phrase.title(), score + len(words), "Repeated study concept"))

    for word, score in unigrams.most_common(limit * 4):
        if len(word) < 4 or word in STOPWORDS or word in TOPIC_EXCLUSIONS:
            continue
        if word not in TOPIC_HINTS:
            continue
        label = word.title()
        if label.lower() not in {topic.lower() for topic, _, _ in candidates}:
            candidates.append((label, score, "High-frequency keyword in the source"))

    results = []
    seen = set()
    max_score = max(score for _, score, _ in candidates) if candidates else 1
    for label, score, reason in candidates:
        key = label.lower()
        if key in seen:
            continue
        seen.add(key)
        confidence = f"{min(98, int((score / max_score) * 100))}% match"
        results.append({"topic": label, "confidence": confidence, "reason": reason})
        if len(results) >= limit:
            break
    return results


def build_core_takeaways(title: str, summary: str, topics: list[dict[str, str]], goal: str | None = None) -> list[str]:
    takeaways = []
    if title:
        takeaways.append(f"The source centers on {title.strip()} and frames the study session around that material.")
    for sentence in split_sentences(summary)[:2]:
        takeaways.append(sentence)
    if topics:
        names = ", ".join(topic["topic"] for topic in topics[:3])
        takeaways.append(f"The strongest recurring themes are {names}.")
    if goal:
        takeaways.append(f"For your learning goal, focus on how the material connects to {goal.strip()}.")
    return takeaways[:4]


def build_review_plan(summary: str, topics: list[dict[str, str]], goal: str | None = None) -> list[str]:
    plan: list[str] = []
    top_topics = [topic["topic"] for topic in topics[:3]]
    if goal:
        plan.append(f"Start with your goal: {goal.strip()}, and use the summary to decide what matters most.")
    if top_topics:
        plan.append(f"Review these core ideas first: {', '.join(top_topics)}.")
    summary_sentences = split_sentences(summary)
    if summary_sentences:
        plan.append(f"Practice explaining this big idea aloud: {summary_sentences[0]}")
    plan.append("Finish with the quiz and follow-up chat to check weak spots before you move on.")
    return plan[:4]


def _topic_keywords(topic_label: str, text: str) -> list[str]:
    topic_tokens = [token for token in tokenize(topic_label) if token not in STOPWORDS]
    context = Counter(tokenize(text))
    extras = [
        word
        for word, _ in context.most_common(30)
        if word not in topic_tokens and word not in TOPIC_EXCLUSIONS
    ]
    return list(dict.fromkeys(topic_tokens + extras[:4]))


def _build_reflection_question(question_id: str, prompt: str, keyword_source: str) -> QuizQuestion:
    keywords = [token for token in tokenize(keyword_source) if token not in TOPIC_EXCLUSIONS][:6]
    if not keywords:
        keywords = ["main", "idea", "context"]
    answer_guide = (
        "A strong answer should state the main idea, include one supporting detail, "
        "and connect it to how you would study or apply it."
    )
    explanation = "This checks whether the learner can explain the concept clearly and use it in a study context."
    return QuizQuestion(
        question_id=question_id,
        prompt=prompt,
        answer_guide=answer_guide,
        explanation=explanation,
        keywords=keywords,
    )


def generate_quiz(summary: str, topics: list[dict[str, str]], source_text: str) -> list[QuizQuestion]:
    sentences = split_sentences(source_text or summary)
    ranked_sentences = sorted(
        sentences,
        key=lambda sentence: (_sentence_learning_score(sentence), len(tokenize(sentence))),
        reverse=True,
    )
    questions: list[QuizQuestion] = []

    for idx, sentence in enumerate(ranked_sentences[:2], start=1):
        keywords = [
            token
            for token in list(dict.fromkeys(tokenize(sentence)))
            if token not in TOPIC_EXCLUSIONS
        ][:6]
        prompt = f"In your own words, explain this idea from the source: {sentence}"
        answer_guide = f"A strong answer should mention: {', '.join(keywords[:4]) or 'the main idea of the sentence'}."
        explanation = "This checks whether the learner can restate the central idea instead of repeating it verbatim."
        questions.append(
            QuizQuestion(
                question_id=f"q{idx}",
                prompt=prompt,
                answer_guide=answer_guide,
                explanation=explanation,
                keywords=keywords[:5],
            )
        )

    for offset, topic in enumerate(topics[:3], start=len(questions) + 1):
        label = topic["topic"]
        keywords = _topic_keywords(label, source_text)[:6]
        prompt = f"Why is '{label}' important in this material, and how would you use it while studying?"
        answer_guide = (
            f"Discuss what {label} refers to, why it matters in context, and one practical way to review or apply it."
        )
        explanation = "This checks understanding plus transfer: not just what the concept is, but how to use it."
        questions.append(
            QuizQuestion(
                question_id=f"q{offset}",
                prompt=prompt,
                answer_guide=answer_guide,
                explanation=explanation,
                keywords=keywords,
            )
        )

    fallback_sentences = split_sentences(summary)
    for sentence in fallback_sentences:
        if len(questions) >= 3:
            break
        prompt = f"How does this summary point relate to the rest of the source? {sentence}"
        questions.append(_build_reflection_question(f"q{len(questions) + 1}", prompt, sentence))

    fallback_topic_labels = [topic["topic"] for topic in topics]
    if not fallback_topic_labels:
        fallback_topic_labels = ["the main objective", "the core concept", "practical revision"]
    for label in fallback_topic_labels:
        if len(questions) >= 3:
            break
        prompt = f"Give a short study explanation for {label} and include one practical example."
        questions.append(_build_reflection_question(f"q{len(questions) + 1}", prompt, label))

    for index, question in enumerate(questions, start=1):
        question.question_id = f"q{index}"
    return questions[:5]


def evaluate_answer(question: QuizQuestion, answer: str) -> dict[str, object]:
    answer_tokens = {canonicalize_token(token) for token in tokenize(answer)}
    normalized_keywords = [canonicalize_token(keyword) for keyword in question.keywords]
    keyword_hits = [keyword for keyword in normalized_keywords if keyword in answer_tokens]
    coverage = len(keyword_hits) / max(1, len(normalized_keywords))
    long_enough = len(answer.strip().split()) >= 8
    score = min(100, int((coverage * 80) + (25 if long_enough else 0)))
    verdict = "correct" if score >= 70 else "needs work"
    missing = [keyword for keyword in normalized_keywords if keyword not in answer_tokens]
    reasoning_bits = []
    if keyword_hits:
        reasoning_bits.append(f"You covered: {', '.join(keyword_hits[:4])}.")
    if missing:
        reasoning_bits.append(f"To improve it, mention: {', '.join(missing[:4])}.")
    if not long_enough:
        reasoning_bits.append("Add a little more detail so the explanation shows real understanding.")
    reasoning = " ".join(reasoning_bits) or "Your answer should address the central idea and supporting details more directly."
    return {
        "score": score,
        "verdict": verdict,
        "isCorrect": verdict == "correct",
        "reasoning": reasoning,
        "answerGuide": question.answer_guide,
    }


def build_resource_recommendations(topics: list[dict[str, str]], title: str, goal: str | None = None) -> list[dict[str, str]]:
    seed_topics = [
        topic["topic"]
        for topic in topics
        if topic["topic"].lower() not in GENERIC_TOPIC_LABELS
        and (len(topic["topic"].split()) > 1 or topic["topic"].lower() in {"quiz", "chatbot"})
    ][:2]
    if not seed_topics and title:
        seed_topics = [title]
    goal_suffix = normalize_whitespace(goal or "")
    backup_seed_candidates = [goal_suffix, title, "effective study techniques"]
    for candidate in backup_seed_candidates:
        normalized = normalize_whitespace(candidate)
        if not normalized:
            continue
        if normalized.lower() in {item.lower() for item in seed_topics}:
            continue
        seed_topics.append(normalized)
        if len(seed_topics) >= 2:
            break
    if not seed_topics:
        seed_topics = ["study topic"]
    recommendations: list[dict[str, str]] = []
    for topic in seed_topics:
        encoded_video = urllib.parse.quote_plus(normalize_whitespace(f"{topic} explanation {goal_suffix}"))
        encoded_notes = urllib.parse.quote_plus(normalize_whitespace(f"{topic} notes tutorial {goal_suffix}"))
        encoded_practice = urllib.parse.quote_plus(normalize_whitespace(f"{topic} practice questions quiz {goal_suffix}"))
        encoded_audio = urllib.parse.quote_plus(normalize_whitespace(f"{topic} podcast lecture audio {goal_suffix}"))
        recommendations.append(
            {
                "title": f"{topic} video explainers",
                "type": "Video",
                "url": f"https://www.youtube.com/results?search_query={encoded_video}",
                "reason": f"Useful when you want a visual or teacher-led explanation of {topic}.",
            }
        )
        recommendations.append(
            {
                "title": f"{topic} structured notes",
                "type": "Notes",
                "url": f"https://duckduckgo.com/?q={encoded_notes}",
                "reason": f"Helpful for fast revision, worked examples, and concise notes on {topic}.",
            }
        )
        recommendations.append(
            {
                "title": f"{topic} practice questions",
                "type": "Practice",
                "url": f"https://duckduckgo.com/?q={encoded_practice}",
                "reason": f"Best when you want to turn the concept into active recall and self-testing.",
            }
        )
        recommendations.append(
            {
                "title": f"{topic} audio deep dives",
                "type": "Audio",
                "url": f"https://www.youtube.com/results?search_query={encoded_audio}",
                "reason": f"Useful for passive revision while commuting or when you prefer listening-based learning.",
            }
        )
    deduped = []
    seen = set()
    for item in recommendations:
        key = item["title"].lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
        if len(deduped) >= 6:
            break
    return deduped


def chunk_text(text: str, size: int = 420) -> list[str]:
    sentences = split_sentences(text)
    if not sentences:
        return [normalize_whitespace(text)] if text.strip() else []
    chunks: list[str] = []
    current = []
    words = 0
    for sentence in sentences:
        sentence_words = len(sentence.split())
        if current and words + sentence_words > size:
            chunks.append(" ".join(current))
            current = [sentence]
            words = sentence_words
        else:
            current.append(sentence)
            words += sentence_words
    if current:
        chunks.append(" ".join(current))
    return chunks


def _rank_support_sentences(question: str, text: str, topics: list[dict[str, str]], limit: int = 4) -> list[str]:
    focus = _question_focus(question)
    scored: list[tuple[float, str]] = []
    for sentence in split_sentences(text):
        tokens = {canonicalize_token(token) for token in tokenize(sentence)}
        overlap = len(focus & tokens)
        score = overlap * 2
        score += _sentence_learning_score(sentence)
        if any(topic["topic"].lower() in sentence.lower() for topic in topics[:3]):
            score += 1
        if len(sentence.split()) < 8:
            score -= 0.5
        scored.append((score, sentence))
    scored.sort(key=lambda item: item[0], reverse=True)
    supports = []
    seen = set()
    for score, sentence in scored:
        if score <= 0:
            continue
        key = sentence.lower()
        if key in seen:
            continue
        seen.add(key)
        supports.append(sentence)
        if len(supports) >= limit:
            break
    return supports


def _question_focus(question: str) -> set[str]:
    tokens = {canonicalize_token(token) for token in tokenize(question) if token not in QUESTION_VERBS}
    expanded = set(tokens)
    for token in list(tokens):
        expanded.update(QUESTION_EXPANSIONS.get(token, set()))
    tokens = expanded
    return tokens


def answer_question(question: str, source_text: str, summary: str, topics: list[dict[str, str]]) -> dict[str, object]:
    focus = _question_focus(question)
    combined_text = normalize_whitespace(f"{summary} {source_text}")
    if not combined_text:
        return {
            "answer": "I do not have enough extracted material yet to answer that well. Try running a new analysis or use a source with more readable text.",
            "supports": [],
        }
    supports = _rank_support_sentences(question, combined_text, topics)
    if not supports:
        supports = [summary] if summary else [combined_text[:300]]

    if {"topic", "topics", "theme", "themes"} & focus and topics:
        answer = (
            f"The key topics are {', '.join(topic['topic'] for topic in topics[:4])}. "
            f"The source especially emphasizes {supports[0]}"
        )
        return {"answer": answer, "supports": supports[:2]}

    if {"feature", "features", "include", "includes", "capability", "capabilities"} & focus:
        feature_lines = " ".join(supports[:3])
        answer = f"The main features described in the source are: {feature_lines}"
        return {"answer": answer, "supports": supports[:2]}

    lead = supports[0]
    follow = supports[1] if len(supports) > 1 else ""
    answer_parts = [f"From the extracted material, the clearest answer is: {lead}"]
    if follow:
        answer_parts.append(f"Another relevant detail is: {follow}")
    if topics:
        answer_parts.append(
            f"This question connects most strongly to {', '.join(topic['topic'] for topic in topics[:2])}."
        )
    return {"answer": " ".join(answer_parts), "supports": supports[:2]}
