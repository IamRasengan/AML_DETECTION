"""Environment configuration for the AML agent."""
import os
from dotenv import load_dotenv

load_dotenv()

# LLM provider
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# If no OpenAI key, fall back to a free local LLM configuration is supported
# via langchain_community and ollama. For the demo we use a deterministic local
# planner so the agent works with zero API keys.

USE_LOCAL_LLM = not OPENAI_API_KEY

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
TRANSACTIONS_CSV = os.path.join(DATA_DIR, "transactions.csv")
FEATURES_PARQUET = os.path.join(DATA_DIR, "engineered_features.parquet")
MODEL_PATH = os.path.join(DATA_DIR, "lightgbm_model.txt")
EDA_CACHE = os.path.join(DATA_DIR, "eda_summary.json")

# AML risk thresholds
RISK_THRESHOLDS = {"low": 0.30, "medium": 0.60, "high": 0.85}

# Detector rule weights
RULE_WEIGHTS = {
    "rule_structuring": 0.85,
    "rule_smurfing": 0.65,
    "rule_rapid_cashout": 0.80,
    "rule_off_hours": 0.35,
    "rule_round_amounts": 0.45,
    "rule_velocity": 0.50,
    "rule_fan_out": 0.70,
    "rule_fan_in": 0.70,
    "rule_cycle": 0.85,
    "rule_velocity_acc": 0.40,
}

# Score fusion weights
ML_WEIGHT = 0.6
RULE_WEIGHT = 0.4

# AML typology descriptions for explanations
TYPOLOGY_DESCRIPTIONS = {
    "structuring": "Transactions broken into amounts just below reporting thresholds ($9,000-$9,999 range) to evade Currency Transaction Report filing.",
    "smurfing": "Multiple small deposits across accounts in a short window, indicating smurfing of illicit cash.",
    "layering": "Rapid movement of funds through multiple accounts/currencies to obscure the audit trail (fan-out + fan-in pattern).",
    "fan_out": "Single source dispersing funds to many counterparties — classic layering signal indicating placement.",
    "fan_in": "Many senders funnelling funds into a single destination — funnel account indicator.",
    "cycle": "Closed-loop transactions where money returns to its origin via one or more intermediaries — round-tripping.",
    "rapid_cashout": "Large inbound transfer quickly followed by cash withdrawal — placement-to-integration.",
    "round_amounts": "High proportion of round-dollar transactions ($10,000, $50,000) which is statistically rare in normal commerce.",
    "velocity": "Transaction frequency far exceeds the customer baseline — burst of activity indicating urgency.",
    "off_hours": "Transactions occurring repeatedly outside normal banking hours (2-5 AM local time) — often observed in mule accounts.",
}
