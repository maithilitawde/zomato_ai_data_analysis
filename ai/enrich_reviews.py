import os
import json
import snowflake.connector
from google import genai
from dotenv import load_dotenv

load_dotenv()

MODEL = "gemini-3.5-flash-lite"

SAMPLE_N = 10
TOPICS = [
    "food quality",
    "delivery",
    "pricing",
    "service",
    "packaging",
    "other"
]

# Initialize Gemini client
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))


SYSTEM_PROMPT = f"""
You classify customer reviews for a food delivery app.

For the review you are given, return:

- sentiment_label: positive, negative, or neutral
- sentiment_score: a number between -1.0 and 1.0
- topic: one of {TOPICS}
- key_issue: a short phrase of 6 words or less
  describing the main issue in the review.
  If there is no issue, return null.

Classify the review accurately.
"""


# Connect to Snowflake
def get_connection():
    return snowflake.connector.connect(
        user=os.getenv("SNOWFLAKE_USER"),
        password=os.getenv("SNOWFLAKE_PASSWORD"),
        account=os.getenv("SNOWFLAKE_ACCOUNT"),
        warehouse=os.getenv("SNOWFLAKE_WAREHOUSE"),
        database=os.getenv("SNOWFLAKE_DATABASE"),
        schema=os.getenv("SNOWFLAKE_SCHEMA"),
    )


# Create output table
def create_output_table(cursor):
    cursor.execute("CREATE SCHEMA IF NOT EXISTS ZOMATO.AI")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ZOMATO.AI.REVIEW_ENRICHED (
            REVIEW_ID STRING,
            SENTIMENT_LABEL STRING,
            SENTIMENT_SCORE FLOAT,
            TOPIC STRING,
            KEY_ISSUE STRING,
            MODEL STRING,
            ENRICHED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
        )
    """)


# Fetch reviews that haven't been enriched yet
def get_reviews_to_enrich(cursor):
    cursor.execute(f"""
        SELECT REVIEW_ID, COMMENT
        FROM ZOMATO.RAW.REVIEWS
        WHERE REVIEW_ID NOT IN (
            SELECT REVIEW_ID
            FROM ZOMATO.AI.REVIEW_ENRICHED
        )
        LIMIT {SAMPLE_N}
    """)

    return cursor.fetchall()


# Classify one review using Gemini
def classify_review(comment):

    response = client.models.generate_content(
        model=MODEL,
        contents=comment,
        config={
            "system_instruction": SYSTEM_PROMPT,
            "temperature": 0,
            "response_mime_type": "application/json",
            "response_json_schema": {
                "type": "OBJECT",
                "properties": {
                    "sentiment_label": {
                        "type": "STRING",
                        "enum": ["positive", "negative", "neutral"]
                    },
                    "sentiment_score": {
                        "type": "NUMBER",
                        "minimum": -1.0,
                        "maximum": 1.0
                    },
                    "topic": {
                        "type": "STRING",
                        "enum": TOPICS
                    },
                    "key_issue": {
                        "anyOf": [
                            {"type": "STRING"},
                            {"type": "NULL"}
                        ]
                    }
                },
                "required": [
                    "sentiment_label",
                    "sentiment_score",
                    "topic",
                    "key_issue"
                ]
            }
        }
    )

    answer = response.text

    return json.loads(answer)


# Save enriched reviews into Snowflake
def save_results(cursor, results):

    if not results:
        print("No results to save.")
        return

    print(f"Saving {len(results)} enriched reviews to Snowflake...")

    cursor.executemany(
        """
        INSERT INTO ZOMATO.AI.REVIEW_ENRICHED
            (REVIEW_ID, SENTIMENT_LABEL, SENTIMENT_SCORE,
             TOPIC, KEY_ISSUE, MODEL)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        results,
    )


# Main execution
def main():

    conn = None
    cursor = None

    try:
        conn = get_connection()
        cursor = conn.cursor()

        create_output_table(cursor)

        reviews = get_reviews_to_enrich(cursor)

        if not reviews:
            print("No new reviews to enrich.")
            return

        print(f"Enriching {len(reviews)} reviews...")

        results = []

        for review_id, comment in reviews:

            if not comment:
                print(f"Skipping review {review_id}: empty comment")
                continue

            print(f"Classifying review {review_id}: {comment}")

            try:
                labels = classify_review(comment)

                print(f"Labels for review {review_id}: {labels}")

                results.append((
                    review_id,
                    labels["sentiment_label"],
                    labels["sentiment_score"],
                    labels["topic"],
                    labels["key_issue"],
                    MODEL
                ))

            except Exception as e:
                print(
                    f"Error occurred while classifying "
                    f"review {review_id}: {e}"
                )

        save_results(cursor, results)

        conn.commit()

        print(f"Saved {len(results)} enriched reviews to Snowflake.")

    except Exception as e:
        if conn:
            conn.rollback()
        print(f"Pipeline failed: {e}")

    finally:
        if cursor:
            cursor.close()

        if conn:
            conn.close()


if __name__ == "__main__":
    main()
