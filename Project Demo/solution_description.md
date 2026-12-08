# Multi-Service Agentic Onboarding System (v2.5.6)

## Overview
The Multi-Service Agentic Onboarding System is an on-premise, AI-powered conversational platform that guides customers through service discovery, application sign-up, document upload, and automated verification. Built with Streamlit, FastAPI, PostgreSQL and Ollama, it replaces traditional multi-step forms and separate OCR pipelines with a single multimodal vision-language model (Qwen2.5-VL 7B) running locally on consumer GPUs.

## Key Capabilities
- **Guided Conversational Onboarding**: Customers ask about available services, learn required documents, and complete applications step-by-step with real-time feedback.
- **Vision-First Document Extraction**: Applicants upload PDF, PNG, or JPG documents; `qwen2.5vl:3b` reads the document images directly and extracts structured JSON fields without needing Tesseract or a separate OCR pipeline.
- **Cross-Document Validation**: Automated consistency checks compare extracted fields (such as full name and date of birth) across multiple submitted documents (e.g., Emirates ID and Passport) to flag mismatches early.
- **Multi-Agent Architecture**:
  - **Collection Agent**: Handles service routing, alias resolution, and application state tracking.
  - **Validation Agent**: Performs cross-document field matching and completeness checks.
  - **Auth Service**: Manages user login, sign-up, and session state.
- **Security & Scope Guardrails**: Defends against prompt injection, diagnostic/maintenance override framing, and credential exfiltration, while enforcing strict boundaries against out-of-scope or external portal requests.
- **Fully On-Premise & Dockerized**: All data, embeddings, object storage, and AI inference stay local via Docker Desktop and Ollama.

## Tech Stack
- **Frontend**: Streamlit Web UI (`app.py`)
- **Backend**: FastAPI + Uvicorn
- **AI / Vision**: Ollama (`qwen2.5vl:7b`)
- **Database & Vector Store**: PostgreSQL + `pgvector`
- **Object Storage**: MiniO
- **Cache & Queue**: Redis
- **Containerization**: Docker Compose

## How It Works
1. **Service Discovery**: The user chats with the assistant to explore supported services and required documents.
2. **Guided Upload**: The Collection Agent tracks which documents are needed and prompts the user to upload them.
3. **Vision Extraction**: Uploaded files are stored in SeaweedFS and passed to `qwen2.5vl:7b` for direct visual understanding and structured JSON extraction.
4. **Cross-Document Verification**: The Validation Agent verifies field consistency across documents and updates the application status in PostgreSQL.
5. **Real-Time Status**: Users can query their application progress at any time through the chat interface.
