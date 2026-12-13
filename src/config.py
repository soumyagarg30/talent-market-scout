import os

from dotenv import load_dotenv

load_dotenv()
MIN_POSTINGS = int(os.getenv("MIN_POSTINGS", "15"))
BATCH_SIZE, CAP = 4, 500
APPROVE = os.getenv("REQUIRE_PLAN_APPROVAL", "").lower() == "true"
CURRENCY = {
    "in": "INR",
    "us": "USD",
    "gb": "GBP",
    "ca": "CAD",
    "au": "AUD",
    "de": "EUR",
    "fr": "EUR",
}
