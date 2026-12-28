# ⚖️ Nexus Legal AI

### Agentic AI-Powered Legal Research & Assistance Platform

Nexus Legal AI is a full-stack intelligent legal assistance platform designed to simplify Indian legal research, analyze Supreme Court judgments, process legal documents, and provide context-aware conversational assistance.

The platform combines Agentic AI, Retrieval-Augmented Generation (RAG), Natural Language Processing, and Machine Learning to make legal information more accessible.

**🔗 Live Demo:** [nexus-legal-ai.vercel.app](https://nexus-legal-ai.vercel.app)

---

## Key Features

- **Agentic Legal Assistant** — AI-powered conversational assistance for Indian legal queries.
- **Retrieval-Augmented Generation** — Retrieves relevant legal information to support contextual responses.
- **Supreme Court Judgment Analysis** — Assists in understanding complex judgments and legal precedents.
- **Persistent Conversational Memory** — Maintains conversation context using PostgreSQL-backed checkpointing.
- **Legal Document Processing** — Processes legal documents for analysis and summarization.
- **Legal Draft Generation** — Assists users in drafting legal notices and other legal documents.
- **Intelligent Summarization** — Uses NLP and transformer-based models to simplify lengthy legal content.
- **Rate Limiting** — Database-backed request quotas to manage API consumption.
- **Cloud Deployment** — Hosted on Vercel with Supabase-backed persistence.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | Next.js, React.js, TypeScript, Tailwind CSS |
| Backend | Python, FastAPI |
| Agentic AI | LangGraph |
| LLM Inference | Groq API |
| RAG | ChromaDB, MiniLM Embeddings, ONNX |
| Machine Learning | Scikit-learn |
| NLP | Transformers, T5-small |
| Database | PostgreSQL, Supabase |
| Deployment | Docker, Vercel |
| Version Control | Git, GitHub |

---

## System Architecture

```mermaid
flowchart TD
    A[User] --> B[Next.js Frontend]
    B --> C[FastAPI Backend]
    C --> D[Request Validation and Rate Limiting]
    D --> E[LangGraph Agent]
    E --> F[Groq LLM]
    E --> G[Legal Research and RAG]
    E --> H[Document Processing and NLP]
    G --> I[ChromaDB Vector Store]
    G --> J[MiniLM Embeddings]
    E <--> K[Supabase PostgreSQL]
    K --> L[Conversation Checkpoints]
    D <--> M[Chat Quota Table]
    F --> N[Response Generation]
    G --> N
    H --> N
    N --> B
```

---

## How It Works

1. The user submits a legal query through the Next.js interface.
2. FastAPI receives and validates the request.
3. The backend checks the applicable request quota.
4. The LangGraph agent processes the query and selects relevant capabilities.
5. Legal information is retrieved through the RAG pipeline when applicable.
6. Groq-powered inference generates a contextual response.
7. PostgreSQL-backed checkpointing supports persistent conversation memory.
8. The generated response is returned to the user.

---

## Core AI Components

### Agentic AI

LangGraph enables coordinated AI workflows and tool-based processing for legal assistance.

### Retrieval-Augmented Generation

The retrieval pipeline combines vector search with semantic embeddings to provide relevant legal context for response generation.

### Natural Language Processing

Transformer-based models and NLP techniques support legal text processing, information extraction and summarization.

### Persistent Memory

Supabase PostgreSQL stores conversation checkpoints, allowing the application to maintain context across interactions.

---

## Project Structure

```text
Nexus-Legal