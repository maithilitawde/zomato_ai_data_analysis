# Zomato AI Data Analytics Pipeline

An end-to-end data engineering and AI project built on a Zomato-style food delivery dataset (**10M orders, 300K reviews, ~150K restaurants**). Raw files move from AWS S3 into Snowflake, get modeled with dbt, run on a schedule in Apache Airflow, and are enriched with LLMs. There are also two Streamlit apps: a RAG chatbot over reviews and a text-to-SQL interface.

> 🎥 **Demo video:** _add link here_

## Architecture

```
CSV files ──► AWS S3 ──► Snowflake (RAW) ──► dbt (STAGING ──► MARTS) ──► Streamlit apps
                              ▲                    │                    • RAG review chatbot
                              │                    ▼                    • Text-to-SQL
                         Airflow DAG ──► Gemini review enrichment (AI schema)
```

## Tech Stack

| Layer | Tools |
|---|---|
| Storage | AWS S3 (external stage) |
| Warehouse | Snowflake |
| Transformation | dbt (dbt-snowflake 1.8) |
| Orchestration | Apache Airflow 3 (Docker Compose) |
| AI / LLM | Google Gemini (`gemini-3.5-flash-lite`, `gemini-embedding-001`) |
| Apps | Streamlit, Python |

## Pipeline (Airflow DAG `zomato_batch`, runs daily)

```
reload_raw ──► dbt_build_core ──► enrich_reviews ──► dbt_build_ai
```

1. **reload_raw**: `COPY INTO` loads 7 tables from the S3 stage into `ZOMATO.RAW`.
2. **dbt_build_core**: builds and tests the staging and mart models (excluding AI models).
3. **enrich_reviews**: Gemini classifies each new review by sentiment label and score, topic, and key issue, then writes the results to `ZOMATO.AI.REVIEW_ENRICHED`.
4. **dbt_build_ai**: builds the AI-dependent mart (`marts_review_insights`).

## Data Model (dbt)

- **Staging:** `stg_orders`, `stg_order_items`, `stg_restaurants`, `stg_users`, `stg_food`, `stg_menu`, `stg_reviews`
- **Dimensions:** `dim_customer`, `dim_restaurants`, `dim_food`, `dim_date`
- **Facts:** `fct_orders` (incremental, merge on `order_id`), `fact_order_items`
- **Marts:** `mart_daily_city_revenune`, `mart_restaurant_performance`, `mart_delivery_sla` (p50/p90 delivery time), `marts_review_insights`
- **Tests:** unique and not-null keys, referential integrity (`fct_orders` → `dim_customer`), accepted values for `order_status`

## AI Features

| Script | What it does |
|---|---|
| `ai/enrich_reviews.py` | LLM enrichment of reviews into structured JSON (sentiment, topic, key issue), stored in Snowflake |
| `ai/rag_chat.py` | Streamlit RAG chatbot: embeds reviews, retrieves the top-5 by cosine similarity, answers only from those reviews |
| `ai/text_to_sql.py` | Streamlit text-to-SQL: Gemini writes a SELECT query over the marts, which is checked against blocked keywords before it runs and charted when possible |

## Project Structure

```
├── ai/                  # LLM enrichment, RAG chatbot, text-to-SQL
├── airflow/
│   ├── dags/zomato_batch.py
│   ├── Dockerfile
│   └── docker-compose.yaml
└── zomato/              # dbt project
    ├── models/staging/
    ├── models/marts/
    └── macros/
```

## Running Locally

**Prerequisites:** a Snowflake account, an S3 bucket with an external stage (`ZOMATO.RAW.ZOMATO_RAW_STAGE`), a Gemini API key, and Docker.

1. Create `.env` files in `airflow/` and `ai/` with: `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER`, `SNOWFLAKE_PASSWORD`, `SNOWFLAKE_WAREHOUSE`, `SNOWFLAKE_DATABASE`, `SNOWFLAKE_SCHEMA`, `GEMINI_API_KEY`
2. Add a dbt `profiles.yml` in `zomato/` (not committed).
3. Start Airflow and trigger the DAG:
   ```bash
   cd airflow && docker compose up -d     # UI at http://localhost:8080
   ```
4. Run the apps:
   ```bash
   cd ai
   streamlit run rag_chat.py
   streamlit run text_to_sql.py
   ```

Credentials and raw data are excluded from this repo.

## Acknowledgement

Built by following [Darshil Parmar's "Zomato AI Data Analytics" tutorial](https://youtu.be/kYwaNMQ3XT8), implemented with Google Gemini as the LLM provider.
