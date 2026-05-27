# MediLens Architecture

```mermaid
flowchart LR
    UI["React UI"] --> API["FastAPI API"]
    API --> OCR["OCR service: text/PDF/EasyOCR"]
    OCR --> Parser["Lab parser"]
    Parser --> Flags["Abnormal value detection"]
    Flags --> Summary["Non-diagnostic summary"]
    Flags --> Diet["Diet plan generator: Ollama or local fallback"]
    Summary --> DB[("SQLite")]
    Diet --> DB
    DB --> Trends["Trend and compare analysis"]
    DB --> Search["Search scoring"]
    Search --> UI
    Trends --> UI
    DB --> JSON["Structured JSON output"]
    JSON --> UI
```

MediLens v1 is intentionally local-first. The heavy OCR dependency is optional at runtime for scanned images, while text fixtures keep the demo and tests reliable on a fresh machine.
