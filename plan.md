# E-commerce Product Intelligence Engine

## Goal

Build an AI-powered product search engine that allows users to ask natural language questions about a product catalog.

Example queries:

* Show me lightweight laptops under ₹50,000
* Find gaming laptops with 16GB RAM
* Recommend phones with good cameras below ₹30,000
* Compare Dell Inspiron and HP Pavilion

The system should understand user intent, search products semantically, apply filters, rank results, and explain recommendations.

---

# Tech Stack

## Frontend

* React
* Vite
* Tailwind CSS

## Backend

### Node.js API

* Express.js
* Handles frontend requests
* Communicates with Python AI service

### Python AI Service

* FastAPI
* Sentence Transformers
* Qdrant
* Groq LLM

## Database

* MongoDB (optional)
* Qdrant Vector Database

---

# Architecture

User Query
↓
React Frontend
↓
Node.js Backend
↓
Python AI Service
↓
Query Understanding
↓
Qdrant Search
↓
Ranking
↓
LLM Explanation
↓
Frontend Results

---

# Phase 1 - Project Setup

## Tasks

* `[x]` Create monorepo structure

project/
├── client/
├── server/
├── ai-service/
└── datasets/

### Client

* `[x]` Create React app
* `[x]` Install Tailwind
* `[x]` Setup routing

### Server

* `[x]` Create Express server
* `[x]` Configure CORS
* `[x]` Create API structure

### AI Service

* `[x]` Create FastAPI app
* `[x]` Setup virtual environment
* `[x]` Install dependencies

### Qdrant

* `[x]` Run via Docker
* `[x]` Verify local connection

Deliverable:

* `[x]` All services start successfully

---

# Phase 2 - Product Data Ingestion

## Goal

Upload CSV or JSON product catalogs.

### Tasks

Create upload endpoint:

POST /upload-catalog

Supported formats:

* CSV
* JSON

Parse product fields:

* Product Name
* Brand
* Category
* Price
* Description
* Rating
* Battery Life
* Weight
* RAM
* Storage

Store raw products.

Deliverable:

* Product catalog successfully uploaded

---

# Phase 3 - Embedding Generation

## Goal

Convert products into vectors.

### Model

Sentence Transformers

Recommended model:

all-MiniLM-L6-v2

### Embedding Text

Example:

Product: Dell Inspiron
Price: 45000
Weight: 1.4kg
Battery: 8 hours
Description: Lightweight laptop for students

Generate embedding.

Store in Qdrant.

Deliverable:

* Product vectors visible in Qdrant

---

# Phase 4 - Search Pipeline

## Goal

Natural language product search.

### Flow

User Query
↓
Embedding
↓
Qdrant Similarity Search
↓
Top Products

Example:

Query:

lightweight laptops with good battery

Return:

* Dell Inspiron
* Acer Aspire
* HP Pavilion

Deliverable:

* Semantic search working

---

# Phase 5 - Query Understanding

## Goal

Extract filters from user queries.

Example:

Show me laptops under ₹50k with good battery

Extract:

{
"category": "laptop",
"max_price": 50000,
"battery": "good"
}

### Use LLM

Groq

Deliverable:

* Structured query extraction

---

# Phase 6 - Hybrid Search

## Goal

Combine semantic search with metadata filtering.

Example:

Semantic Match:
good battery

Filters:
price < 50000
weight < 1.5kg

Implementation:

Qdrant Search
+
Payload Filters

Deliverable:

* Accurate filtered results

---

# Phase 7 - Recommendation Explanation

## Goal

Explain every recommendation.

Example:

Dell Inspiron

Why this product?

✓ Price ₹45,000
✓ Weight 1.4kg
✓ Battery 8 hours
✓ Matches lightweight laptop requirement

Use LLM to generate explanation.

Deliverable:

* Explanation cards

---

# Phase 8 - Frontend UI

## Pages

### Upload Page

Features:

* Upload CSV
* Upload JSON
* Show upload status

### Search Page

Features:

* Search box
* Suggested queries

### Results Page

Show:

* Product Card
* Match Score
* Explanation
* Product Details

Deliverable:

* Fully functional UI

---

# Phase 9 - Product Comparison

## Goal

Compare products side-by-side.

Example:

Compare Dell Inspiron and HP Pavilion

Display:

| Feature | Dell | HP |
| ------- | ---- | -- |
| Price   | ✓    | ✓  |
| Weight  | ✓    |    |
| Battery |      | ✓  |

Deliverable:

* Comparison view

---

# Phase 10 - Deployment

## Frontend

Vercel

## Backend

Render

## AI Service

Render

## Qdrant

Qdrant Cloud or Docker VPS

Deliverable:

* Public live application

---

# Future Enhancements

## Reranking

Qdrant Top 20
↓
Cross Encoder
↓
Top 5 Results

## Multi-Catalog Search

Search across:

* Laptops
* Phones
* Headphones

## User Accounts

* Save searches
* Save favorites

## Analytics Dashboard

Track:

* Most searched products
* Search trends

## Conversational Shopping Assistant

Example:

User: I need a laptop

AI: What's your budget?

User: ₹50,000

AI: Do you prioritize battery or performance?

AI recommends products.

---

# Skills Demonstrated

* React
* Node.js
* Express
* Python
* FastAPI
* REST APIs
* RAG
* Vector Databases
* Qdrant
* Embeddings
* LLM Integration
* Hybrid Search
* Product Ranking
* AI Engineering
* Full Stack Development
