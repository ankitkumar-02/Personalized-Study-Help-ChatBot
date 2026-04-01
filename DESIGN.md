# Study Atlas Design File

This file documents the product and interface design for **Study Atlas** (Topic 5: Personalized Study Help ChatBot).

## 1. Product Intent

Study Atlas is designed as a single-screen learning workspace where users can:

- ingest learning content from link/path/upload
- transform raw content into a clear study pack
- test understanding with interactive quiz questions
- clarify doubts using follow-up chat

The product direction is:

- fast onboarding (first result in one click)
- low-friction revision (summary -> plan -> quiz -> chat)
- confidence-oriented feedback (reasoning, not just right/wrong)

## 2. Target Users

- Students preparing for exams, vivas, and concept revision
- Learners consuming mixed-format material (PDF/video/notes/archives)
- Users who need both passive and active learning in one place

## 3. Core UX Flow

1. Source Intake
- User drops a file, uses a link/path, or clicks the provided sample path
- User optionally sets a learning goal

2. Analysis
- App retrieves and extracts content
- App generates summary, takeaways, topics, recommendations, quiz, and review plan

3. Self-Assessment
- User answers generated quiz questions
- App evaluates correctness and explains reasoning

4. Clarification
- User asks follow-up questions in chat
- App responds based on extracted context

## 4. Information Architecture

Main layout sections:

- Hero / Product Intro
- Source Intake Panel
- Summary
- Core Ideas
- Quick Review Plan
- Topic Map
- Source Notes
- Recommended Resources
- Quiz
- Follow-up Chat

This order intentionally mirrors a natural study cycle:

`understand -> organize -> expand -> test -> clarify`

## 5. Visual Design System

### Color Direction

Warm paper-like base with academic accents:

- Background family: warm neutral gradients
- Primary accent: teal (`--accent`) for trust and analysis actions
- Secondary accent: terracotta (`--signal`) for emphasis/contrast

Design goals:

- avoid sterile dashboards
- maintain long-session readability
- create an approachable study atmosphere

### Typography

- Display style: serif for section identity and editorial tone
- Body style: UI sans for readability and form clarity

### Shape and Depth

- rounded cards (`--radius: 26px`)
- translucent surfaces with light blur
- soft shadow elevation (`--shadow`)

This gives clear visual grouping without heavy borders.

## 6. Interaction Design

### Intake Interactions

- Drag-and-drop zone with hover/drag visual feedback
- File picker shortcut and sample-path shortcut
- Contextual status messaging (`ready`, `analyzing`, `error`, `done`)

### Analysis Feedback

- Progressive button states (`Build` -> `Analyzing`)
- Results panel hidden until data is ready
- Auto-scroll to results after successful analysis

### Quiz Interactions

- Per-question answer input
- Immediate evaluation response
- Result card with verdict, score, and explanation

### Chat Interactions

- Role-separated bubble styling (`user` and `assistant`)
- Inline failure handling in chat stream
- Keyboard shortcut (`Ctrl+Enter`) for quick send

## 7. Responsive Behavior

Breakpoints:

- `<= 980px`: stack major two-column regions into one-column flow
- `<= 640px`: tighten spacing and adjust display type scale

Mobile intent:

- maintain single-column readability
- keep all actions reachable without horizontal scrolling

## 8. Accessibility Considerations

- Semantic labels for all intake and chat fields
- High contrast between text and background layers
- Keyboard support for drag-drop zone activation (`Enter` / `Space`)
- Explicit status text for operational feedback

## 9. Design-to-Code Mapping

Primary design implementation files:

- `static/index.html`
- `static/styles.css`
- `static/client.js`

Supporting UX logic:

- `studyhelp/server.py`
- `studyhelp/analysis.py`
- `studyhelp/content.py`

## 10. Future Design Iterations

- Add session timeline/history sidebar
- Add topic difficulty and confidence indicators
- Add dark theme variant with equal readability
- Add per-topic progress tracking and spaced-repetition scheduling
- Add export-ready study report view (PDF/print mode)
