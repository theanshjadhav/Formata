import os
import tempfile

storage = tempfile.TemporaryDirectory()
os.environ.update(
    DATABASE_URL="sqlite:///" + storage.name + "/test.db", FORMATA_STORAGE=storage.name
)
for name in (
    "REDIS_URL",
    "S3_BUCKET",
    "OPENAI_API_KEY",
    "GROQ_API_KEY",
    "FORMATA_AI_PROVIDER",
    "SUPABASE_URL",
    "SUPABASE_S3_ENDPOINT",
):
    os.environ.pop(name, None)
