# Study Atlas

Study Atlas is a self-contained web app built from the hackathon PDF brief for **Topic 5: Personalized Study Help ChatBot**.

Design reference: [DESIGN.md](./DESIGN.md)

It supports:

- source intake by content type plus URL or local file path
- drag-and-drop or browser file upload for direct analysis
- automatic content retrieval and text extraction
- structured summary generation
- topic discovery and learning takeaways
- a quick review plan for revision flow
- additional resource recommendations across the web
- quiz generation with answer evaluation and reasoning
- a follow-up chatbot over the extracted material

## Supported content sources

- `PDF`: extracts text with `pypdf`
- `Text/Notes`: supports `.txt`, `.md`, `.json`, and `.csv` with line-aware extraction
- `Video`: supports YouTube transcript extraction when captions are public, otherwise falls back to page metadata
- `Audio`: uses page text or metadata when a direct transcript is not available offline
- `Image`: extracts file metadata and dimensions in offline mode
- `Compressed files`: reads ZIP archives and analyzes text/PDF files inside them
- `Web pages`: extracts title, description, headings, lists, and paragraph text

## Run

1. Make sure Python and `pypdf` are available.
2. Start the app:

```bash
python app.py
```

3. Open [http://127.0.0.1:8001](http://127.0.0.1:8001)

Windows shortcut:

```bat
start-study-atlas.bat
```

## Recommended use

- Drop a PDF or ZIP directly into the upload area for the smoothest workflow.
- Or click `Use Provided PDF Path` to test the bundled hackathon brief instantly.
- Use `Ctrl+Enter` inside the learning-goal box to start analysis quickly.
- Use `Ctrl+Enter` inside chat to send a follow-up question.

## Troubleshooting

- If `http://127.0.0.1:8001` looks outdated or broken, refresh once after restarting the server. The app now serves HTML, CSS, and JS with `no-store` caching.
- If port `8001` is already busy, the server will automatically move to the next free port and print the exact URL in the terminal.
- If the page opens but analysis does nothing, use the upload box or click `Use Provided PDF Path` instead of typing the path manually.

## Notes

- The app is designed to work without installing a web framework.
- Best quality comes from PDFs, text-heavy pages, ZIP bundles with readable files, and YouTube videos with transcripts.
- The current demo keeps session state in memory.
