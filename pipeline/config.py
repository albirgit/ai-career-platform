"""Kya dhoondna hai aur kitna. Keywords/shehar yahan badlein, code mein nahi."""

CITIES = ["Lahore", "Karachi", "Islamabad"]

# Fresh graduates ke liye searches (har source par yehi chalti hain)
KEYWORDS = [
    "intern",
    "trainee",
    "fresh graduate",
    "junior developer",
    "associate software engineer",
    "data analyst",
    "marketing",
    "accountant",
]

# LinkedIn sab se jaldi block karta hai, is liye us par kam searches
LINKEDIN_KEYWORDS = ["intern", "fresh graduate", "junior developer", "data analyst"]

# --- Jooble: roz 100 requests ki had. Har run mein zyada se zyada itni ---
JOOBLE_MAX_REQUESTS_PER_RUN = 40
JOOBLE_HOST = "jooble.org"          # Pakistan wali key ho to "pk.jooble.org" .env mein set karein

# --- Rozee (Apify actor memo23/rozee-scraper): har job $0.001 ---
ROZEE_ACTOR = "memo23/rozee-scraper"
ROZEE_MAX_ITEMS_PER_RUN = 100       # Apify ke free account par actor ek run mein 100 se zyada nahi deta
ROZEE_MAX_PER_QUERY = 25
ROZEE_SINCE_DAYS = 2

# --- JobSpy ---
JOBSPY_RESULTS_PER_SEARCH = 20
LINKEDIN_RESULTS_PER_SEARCH = 10
JOBSPY_HOURS_OLD = 72
JOBSPY_PAUSE_SECONDS = 3            # har search ke beech saans
LINKEDIN_PAUSE_SECONDS = 8          # LinkedIn 429 (block) deta hai, is liye zyada wakfa

# --- Embeddings ---
EMBED_BATCH_SIZE = 64
EMBED_DIM = 384
