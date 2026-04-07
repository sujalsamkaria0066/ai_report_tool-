# AI Report Tool

An AI-powered document analysis and reporting system with a modular backend orchestration pipeline and a ChatGPT-style frontend UI.

---

## 🚀 Architecture Overview

The system follows this flow:

1. **User Input**

   * Query + optional uploaded document

2. **Router Agent**

   * Classifies intent:

     * `rag_only`
     * `analysis_only`
     * `chart_only`
     * `report_only`
     * `hybrid`
     * `download_report`

3. **Execution Pipeline**

   * RAG Agent (document retrieval)
   * Analysis Agent (data extraction & processing)
   * Chart Agent (visualization)
   * Report Agent (structured report generation)

4. **Formatter Agent**

   * Builds a strict structured response for frontend

5. **Frontend**

   * Renders:

     * Text
     * Report
     * Charts
     * Tables
     * Sources
     * Download card (only when explicitly requested)

---

## 🔄 Orchestration Flow

```
User → Router → (RAG / Analysis / Chart / Report) → Formatter → APIResponse → Frontend
```

Orchestrator:

```
backend/app/graph/graph.py
```

Routes:

```
backend/app/graph/routes.py
```

---

## 📂 Project Structure

```
project/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── graph/
│   │   ├── agents/
│   │   ├── services/
│   │   ├── ingestion/
│   │   ├── schemas/
│   │   ├── prompts/
│   │   └── utils/
│   └── requirements.txt

├── frontend/
│   ├── app/page.tsx
│   ├── components/
│   │   ├── chat/
│   │   ├── charts/
│   │   ├── report/
│   │   └── tables/
│   └── lib/
│       ├── api.ts
│       └── types.ts
```

---

## ⚙️ Backend Setup

```bash
cd project/backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Endpoints

* `GET /health`
* `POST /upload`
* `POST /query`

---

## 🌐 Frontend Setup

```bash
cd project/frontend
npm install
npm run dev
```

URL:

```
http://localhost:3000
```

---

## 📊 Supported Flows

### 1. Document Q&A (RAG)

* Upload PDF
* Ask question
* Uses document context only

---

### 2. Chart Generation

* Detects structured data
* Generates bar / line / pie charts

---

### 3. Full Business Report

* Combines:

  * Retrieval
  * Analysis
  * Charts
  * Structured report

---

### 4. Download Report (NEW 🔥)

User must explicitly request:

Examples:

* "download report"
* "pdf de do"
* "export this"

### Behavior:

| Step               | Result                   |
| ------------------ | ------------------------ |
| Report generated   | ❌ No PDF                 |
| User asks download | ✅ PDF card appears       |
| User clicks        | ✅ Frontend generates PDF |

---

## 📄 PDF Generation (Frontend Only)

⚠️ IMPORTANT:

* Backend **does NOT generate PDF**
* Frontend uses:

  * `html2canvas`
  * `jsPDF`

### Features:

* Section-based rendering
* Charts never cut across pages
* Smart page breaks
* Clean layout

---

## 🧠 Smart Routing

Router decides:

| Intent         | Route             |
| -------------- | ----------------- |
| General chat   | `chat`            |
| Document query | `rag_only`        |
| Charts         | `chart_only`      |
| Report         | `report_only`     |
| Full analysis  | `hybrid`          |
| Download       | `download_report` |

---

## 📦 API Response Format

```json
{
  "content": "Summary text",
  "report": {...},
  "charts": [...],
  "tables": [...],
  "sources": [...],
  "download_ready": false
}
```

### Download response

```json
{
  "download_ready": true,
  "file_name": "business-report.pdf"
}
```

---

## 🔒 Strict Rules

### ✅ Allowed

* Use only document data
* Structured output
* Safe defaults

### ❌ Not allowed

* No hallucination
* No external data
* No fake numbers
* No auto download trigger

---

## 🧩 Tech Stack

### Backend

* FastAPI
* LangGraph
* Groq LLM
* HuggingFace embeddings
* Supabase + pgvector

### Frontend

* Next.js
* React
* Chart.js / Recharts
* html2canvas + jsPDF

---

## 🔐 Environment Setup

```bash
cp .env.example .env
```

Required:

* `GROQ_API_KEY`
* `HUGGINGFACE_API_KEY`
* `SUPABASE_URL`
* `SUPABASE_SERVICE_ROLE_KEY`

---

## 🗄️ Supabase Schema

### documents

* id
* file_name
* metadata

### document_chunks

* content
* embedding (vector 384)

---

## 📏 Embedding Model

```
sentence-transformers/all-MiniLM-L6-v2
Dimension: 384
```

---

## 🧪 Config Check

```
GET /config-status
```

Returns:

```json
{
  "groq_configured": true,
  "supabase_configured": true
}
```

---

## 🧠 System Philosophy

* Intent-based routing (not keyword based)
* Always return structured output
* Never crash → fallback gracefully
* Strict report reuse for download
* Separation of concerns:

  * backend = intelligence
  * frontend = rendering

---

## 🏁 Final Notes

* Designed for production-ready AI reporting
* Fully modular multi-agent system
* Easy to extend:

  * new agents
  * new charts
  * new data sources

---

## 💡 Future Improvements

* PDF preview before download
* Multi-report history selection
* Advanced analytics (pandas-ai)
* Real-time streaming UI
* Multi-user sessions

---
